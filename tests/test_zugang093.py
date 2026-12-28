# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Paßwortrichtlinie (Empfehlung mit Rückfrage, harte Regeln nur auf Wunsch, Anzeige vor der Eingabe),
# Schalter „Benutzeranmeldung“ wird durchgesetzt, Liste aller Zugänge (Code, Sitzungen, Token) mit Entziehen und
# „Token neu erzeugen“, eigene Webadressen im Reiter „HTTP / Webseite“. Eigenes HOME, offscreen, nur 127.0.0.1 mit
# freiem Port, nie ein echter Browser (QDesktopServices.openUrl wird ersetzt).
# Mac app 0.9.3: password policy, enforced user sign-in switch, list of all accesses, own web addresses. Own HOME,
# offscreen, loopback with a free port only, never a real browser (openUrl is replaced).
import json, os, sys, tempfile, unittest, urllib.error, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-093-zugang-abc"


def hole(srv, pfad, daten=None, schl=TOKEN, kopf=None):
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                              method="POST" if body is not None else "GET")
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   for k, v in (kopf or {}).items():
      r.add_header(k, v)
   try:
      with urllib.request.urlopen(r, timeout=10) as a:
         roh = a.read()
         return a.status, (json.loads(roh) if a.headers.get("Content-Type", "").startswith("application/json") else roh)
   except urllib.error.HTTPError as x:
      return x.code, json.loads(x.read() or b"{}")


def server(einrichtung=None, **mehr):
   from pyalc7t import httpdienst as H, zustand as Z
   z = Z.Zustand(); z.setzen([], {})
   cfg = dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, heimnetz=False)
   cfg.update(mehr)
   srv = H.Server(z, cfg, einrichtung)
   srv.starten()
   return srv


def neues_konto():
   from pyalc7t import konto as K
   return K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))


# =========================================================================== A2 Paßwortrichtlinie / password policy
class A2_Richtlinie(unittest.TestCase):
   def test_ab_werk_nur_empfehlung(self):
      from pyalc7t import konto as K
      k = neues_konto()
      with self.assertRaises(K.PasswortRegel) as x:
         k.benutzer_anlegen("mathias", "12345", "verwalter")          # fünf Stellen: Rückfrage, keine Sperre
      self.assertFalse(x.exception.hart)
      self.assertEqual(x.exception.code, "passwort_warnung")
      self.assertIn("kürzer als 10 Zeichen", str(x.exception))
      self.assertIn("Trotzdem verwenden?", str(x.exception))
      self.assertIn("shorter than 10 characters", x.exception.text("en"))
      self.assertFalse(k.hat_passwort())                               # nichts still angelegt / nothing silently
      k.benutzer_anlegen("mathias", "12345", "verwalter", trotzdem=True)
      self.assertTrue(k.anmelden("mathias", "12345", "127.0.0.1"))   # kurzes Paßwort meldet sich an / signs in
      # Leerzeichen am Rand: nur Warnung / spaces at the edges: only a warning
      with self.assertRaises(K.PasswortRegel) as x:
         k.benutzer_aendern("mathias", passwort=" lang-genug-aber ")
      self.assertEqual(x.exception.kennungen, ["rand"])
      k.benutzer_aendern("mathias", passwort=" lang-genug-aber ", trotzdem=True)
      # leer geht nie, auch nicht „trotzdem“ / empty never works
      with self.assertRaises(K.PasswortRegel) as x:
         k.benutzer_aendern("mathias", passwort="", trotzdem=True)
      self.assertTrue(x.exception.hart)

   def test_harte_regeln_und_speichern(self):
      from pyalc7t import konto as K
      k = neues_konto()
      k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      k.benutzer_anlegen("kurz", "abc", "bediener", trotzdem=True)
      r = k.richtlinie_setzen(dict(laenge=6, ziffer=True, sonderzeichen=True, gross_klein=True, hart=True))
      self.assertEqual(r, dict(laenge=6, ziffer=True, sonderzeichen=True, gross_klein=True, hart=True))
      self.assertEqual(K.Konto(k.pfad).richtlinie(), r)                # gespeichert / stored
      self.assertEqual(K.richtlinie_aus_datei(k.pfad), r)
      with self.assertRaises(K.PasswortRegel) as x:
         k.benutzer_aendern("chef", passwort="abcdefgh", trotzdem=True)  # hart: trotzdem hilft nicht
      self.assertTrue(x.exception.hart)
      self.assertEqual(x.exception.kennungen, ["ziffer", "sonderzeichen", "gross_klein"])
      self.assertIn("nicht angenommen", str(x.exception))
      k.benutzer_aendern("chef", passwort="Abc-12")
      # Anmelden mit bestehendem kurzem Paßwort geht trotz harter Regel / existing short password still signs in
      self.assertTrue(k.anmelden("kurz", "abc", "127.0.0.1"))
      self.assertIn("Vorschrift", K.regeln_text(r))
      self.assertIn("mit Ziffer", K.regeln_text(r))
      self.assertIn("requirement", K.regeln_text(r, "en"))
      # Mindestlänge ab 1, Unsinn wird gerade gerückt / minimum 1, nonsense corrected
      self.assertEqual(K.richtlinie_normal(dict(laenge=0))["laenge"], 1)
      self.assertEqual(K.richtlinie_normal(dict(laenge="x"))["laenge"], K.MIN_LAENGE)
      k.richtlinie_setzen(dict(laenge=1, ziffer=False, sonderzeichen=False, gross_klein=False, hart=True))
      k.benutzer_aendern("chef", passwort="x")                          # jetzt ganz ohne Rückfrage / no question

   def test_alte_kontodatei_ohne_richtlinie(self):
      from pyalc7t import konto as K
      p = os.path.join(tempfile.mkdtemp(), "Konto.json")
      with open(p, "w", encoding="utf-8") as f:
         json.dump(dict(benutzer=[], sitzungen=[]), f)
      self.assertEqual(K.Konto(p).richtlinie(), K.RICHTLINIE_STANDARD)
      self.assertEqual(K.richtlinie_aus_datei(os.path.join(tempfile.mkdtemp(), "fehlt.json")), K.RICHTLINIE_STANDARD)

   def test_programmsperre(self):
      from pyalc7t import programmsperre as P, konto as K
      with self.assertRaises(K.PasswortRegel):
         P.einschalten("kurz")
      self.assertFalse(P.aktiv())
      P.einschalten("kurz", trotzdem=True)
      self.assertTrue(P.pruefen("kurz"))
      os.remove(P.pfad())


class A2_Api(unittest.TestCase):
   def setUp(self):
      from pyalc7t import konto as K
      self.k = neues_konto()
      self.k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      self.srv = server(K.AppAnmeldung(self.k), benutzer=True)
      self.addCleanup(self.srv.stoppen)
      self.s = hole(self.srv, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None)[1]["schluessel"]

   def test_stand_zeigt_regeln(self):
      c, d = hole(self.srv, "/api/v1/einrichtung/stand", schl=None)
      self.assertEqual(c, 200)
      self.assertTrue(d["benutzeranmeldung"])
      self.assertEqual(d["passwortregeln"]["laenge"], 10)
      self.assertIn("Empfehlung", d["passwortregeln"]["text"])
      c, d = hole(self.srv, "/api/v1/einrichtung/stand?lang=en", schl=None)
      self.assertIn("recommendation", d["passwortregeln"]["text"])
      self.assertIn("passwortregeln", hole(self.srv, "/api/v1/ich", schl=self.s)[1])
      self.assertIn("passwortregeln", hole(self.srv, "/api/v1/benutzer", schl=self.s)[1])

   def test_warncode_und_trotzdem(self):
      c, d = hole(self.srv, "/api/v1/benutzer/anlegen", dict(name="tobi", passwort="12345"), schl=self.s)
      self.assertEqual(c, 400)
      self.assertEqual(d["code"], "passwort_warnung")
      self.assertTrue(d["rueckfrage"])
      self.assertEqual(d["gruende"], ["laenge"])
      self.assertIn("Trotzdem verwenden?", d["meldung"])
      self.assertIsNone(self.k.oeffentlich("tobi"))
      c, d = hole(self.srv, "/api/v1/benutzer/anlegen", dict(name="tobi", passwort="12345", trotzdem=True), schl=self.s)
      self.assertEqual(c, 200, d)
      c, d = hole(self.srv, "/api/v1/benutzer/anlegen?lang=en", dict(name="anna", passwort="123"), schl=self.s)
      self.assertIn("Use it anyway?", d["meldung"])
      # harte Regel einschalten → klare Ablehnung mit Grund / strict rule → clear refusal with reason
      c, d = hole(self.srv, "/api/v1/benutzer/passwortregeln", dict(laenge=8, hart=True), schl=self.s)
      self.assertEqual(c, 200, d)
      self.assertTrue(d["passwortregeln"]["hart"])
      c, d = hole(self.srv, "/api/v1/benutzer/aendern", dict(name="tobi", passwort="12345", trotzdem=True), schl=self.s)
      self.assertEqual((c, d["code"], d["rueckfrage"]), (400, "passwort_regel", False))
      self.assertIn("kürzer als 8 Zeichen", d["meldung"])
      c, d = hole(self.srv, "/api/v1/ich/passwort", dict(alt="chef-chef-chef", neu="kurz"), schl=self.s)
      self.assertEqual(d["code"], "passwort_regel")
      # Bediener darf die Regeln nicht ändern / an operator may not change the rules
      st = hole(self.srv, "/api/v1/anmelden", dict(benutzer="tobi", passwort="12345"), schl=None)[1]["schluessel"]
      self.assertEqual(hole(self.srv, "/api/v1/benutzer/passwortregeln", dict(laenge=1), schl=st)[0], 403)

   def test_dienst_erstverwalter(self):
      from pyalc7t import einrichtung as E
      d = tempfile.mkdtemp()
      e = E.Einrichtung(os.path.join(d, "Dienst.toml"))
      srv = server(e)
      self.addCleanup(srv.stoppen)
      st = hole(srv, "/api/v1/einrichtung/stand", schl=None)[1]
      self.assertFalse(st["passwort_gesetzt"]); self.assertIn("Empfehlung", st["passwortregeln"]["text"])
      c, r = hole(srv, "/api/v1/einrichtung/passwort", dict(benutzer="admin", passwort="12345"), schl=None)
      self.assertEqual((c, r["code"]), (400, "passwort_warnung"))
      c, r = hole(srv, "/api/v1/einrichtung/passwort", dict(benutzer="admin", passwort="12345", trotzdem=True), schl=None)
      self.assertEqual(c, 200, r)
      # Dienst: Benutzeranmeldung ist die normale Betriebsart / service: sign-in is the normal mode
      self.assertEqual(hole(srv, "/api/v1/anmelden", dict(benutzer="admin", passwort="12345"), schl=None)[0], 200)


class A2_Oberflaeche(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def _box(self, antwort):
      """QMessageBox ersetzen und Aufrufe sammeln. / replace QMessageBox and collect calls."""
      from PySide6 import QtWidgets
      self.aufrufe = []
      alt = (QtWidgets.QMessageBox.warning, QtWidgets.QMessageBox.question)
      QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: self.aufrufe.append(("warnung", a[2])))
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: self.aufrufe.append(("frage", a[2])) or antwort)
      def zurueck():
         QtWidgets.QMessageBox.warning, QtWidgets.QMessageBox.question = staticmethod(alt[0]), staticmethod(alt[1])
      self.addCleanup(zurueck)

   def test_passwortdialog(self):
      from PySide6 import QtWidgets
      from pyalc7t import passwortdialog as PD
      d = PD.PasswortDialog(None, "Test", None)
      self.assertIn("mindestens 10 Zeichen", d.regeln.text())         # Regeln VOR der Eingabe / before input
      d.pw1.setText("12345")
      self.assertIn("kürzer als 10 Zeichen", d.live.text())           # Live-Hinweis / live hint
      d.pw2.setText("1234")
      self.assertIn("verschieden", d.live.text())
      self._box(QtWidgets.QMessageBox.No)
      self.assertFalse(d.pruefen_und_annehmen())
      self.assertEqual(self.aufrufe[0][0], "warnung")
      d.pw2.setText("12345")
      self.assertFalse(d.pruefen_und_annehmen())                      # „Nein“ → bleibt offen, Eingabe steht
      self.assertEqual(self.aufrufe[-1][0], "frage"); self.assertEqual(d.pw1.text(), "12345")
      self._box(QtWidgets.QMessageBox.Yes)
      self.assertTrue(d.pruefen_und_annehmen())
      self.assertEqual((d.passwort, d.trotzdem), ("12345", True))
      # harte Regel: Ablehnung mit Grund, Fenster bleibt / strict: refusal with reason, window stays
      h = PD.PasswortDialog(None, "Test", dict(laenge=8, hart=True))
      self.assertIn("Vorschrift", h.regeln.text())
      h.pw1.setText("kurz"); h.pw2.setText("kurz")
      self.assertIn("Nicht erlaubt", h.live.text())
      self._box(QtWidgets.QMessageBox.Yes)
      self.assertFalse(h.pruefen_und_annehmen())
      self.assertEqual(self.aufrufe, [("warnung", self.aufrufe[0][1])]); self.assertIn("kürzer als 8", self.aufrufe[0][1])
      h.pw1.setText("lang-genug"); h.pw2.setText("lang-genug")
      self.assertIn("erfüllt", h.live.text())
      self.assertTrue(h.pruefen_und_annehmen()); self.assertFalse(h.trotzdem)
      r = PD.RichtlinienDialog(None, dict(laenge=4))
      r.hart.setChecked(True); r.ziffer.setChecked(True); r.laenge.setValue(1)
      self.assertEqual(r.werte(), dict(laenge=1, ziffer=True, sonderzeichen=False, gross_klein=False, hart=True))
      self.assertIn("Vorschrift", r.vorschau.text())
      for x in (d, h, r):
         x.deleteLater()

   def test_benutzerdialog_hinweise(self):
      from pyalc7t import schnittstellendialog as SD
      d = SD.BenutzerDialog(None)
      self.assertIn("erst nach „Speichern“", d.findChild(SD.QtWidgets.QLabel, "b_hinweis").text())
      self.assertIn("Empfehlung", d.regeln.text())
      self.assertTrue(d.findChild(SD.QtWidgets.QPushButton, "b_pwregeln"))
      self.assertEqual(d.findChild(SD.QtWidgets.QPushButton, "b_zugaenge").text(), "Zugänge und Handys …")
      d.deleteLater()

   def test_webseiten(self):
      from pyalc7t import webseiten as W
      for seite, felder in ((W.EINRICHTUNG, ("pw_regeln", "pw_live", 'pwSenden("einrichtung/passwort"')),
                            (W.KONTO, ("pn_regeln", "n_regeln", "n_live", "regelnSpeichern", 'pwSenden("benutzer/anlegen"',
                                       'pwSenden("ich/passwort"')),
                            (W.ZUGAENGE, ("zugaenge/entziehen", "zugaenge/token_neu"))):
         for f in felder:
            self.assertIn(f, seite)
      self.assertNotIn("mindestens 10 Zeichen", W.EINRICHTUNG)          # keine feste Zahl mehr / no fixed number
      self.assertIn("function pwPruefen", W.LOTSE)                       # gemeinsam in allen Seiten / shared


# =========================================================================== A3 Schalter Benutzeranmeldung
class A3_Schalter(unittest.TestCase):
   def test_programm_ohne_benutzeranmeldung(self):
      srv = server(None)
      self.addCleanup(srv.stoppen)
      c, d = hole(srv, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None)
      self.assertEqual((c, d["code"]), (403, "benutzeranmeldung_aus"))
      self.assertIn("Schnittstellen → HTTP / Webseite", d["meldung"])
      c, d = hole(srv, "/api/v1/anmelden?lang=en", dict(benutzer="chef", passwort="x"), schl=None)
      self.assertIn("switched off", d["meldung"])
      c, d = hole(srv, "/api/v1/einrichtung/stand", schl=None)
      self.assertEqual(c, 200)
      self.assertFalse(d["benutzeranmeldung"]); self.assertFalse(d["passwort_gesetzt"])
      self.assertEqual(hole(srv, "/api/v1/status")[0], 200)              # Token geht weiter / token still works

   def test_schalter_im_server_durchgesetzt(self):
      from pyalc7t import konto as K
      k = neues_konto(); k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      srv = server(K.AppAnmeldung(k), benutzer=False)
      self.addCleanup(srv.stoppen)
      self.assertEqual(hole(srv, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None)[0], 403)

   def test_verwaltung_abschalten_beendet_sitzungen(self):
      from pyalc7t import schnittstellen as S, konto as K, zustand as Z
      k = K.Konto(K.app_konto_pfad())
      if not k.hat_passwort():
         k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      cfg = S.laden()
      cfg["einwilligung"] = "2026-12-27"
      cfg["http"].update(an=True, port=0, token=TOKEN, benutzer=True)
      z = Z.Zustand(); z.setzen([], {})
      v = S.Verwaltung(z, cfg)
      v.starten()
      self.addCleanup(v.stoppen)
      s = hole(v.http, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None)[1]["schluessel"]
      v.konto_obj.sitzung_gekoppelt("chef", "Handy (per Code gekoppelt)")
      self.assertEqual(hole(v.http, "/api/v1/ich", schl=s)[0], 200)
      neu = dict(cfg["http"], benutzer=False)
      self.assertEqual(S.benutzeranmeldung_umstellen(cfg["http"], neu, v.konto_obj), 1)
      self.assertEqual([x["name"] for x in v.konto_obj.sitzungen()], ["Handy (per Code gekoppelt)"])   # ruht nur
      self.assertEqual(S.benutzeranmeldung_umstellen(neu, neu, v.konto_obj), 0)
      cfg["http"] = neu
      v.starten()
      self.assertIsNone(v.http.einrichtung)
      self.assertEqual(hole(v.http, "/api/v1/ich", schl=s)[0], 401)
      self.assertEqual(hole(v.http, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None)[0], 403)


# =========================================================================== A4 Zugänge / accesses
class A4_Zugaenge(unittest.TestCase):
   def setUp(self):
      from pyalc7t import konto as K, zugriffe
      zugriffe.vergessen()
      self.k = neues_konto()
      self.k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      self.k.benutzer_anlegen("anna", "anna-anna-anna", "bediener")
      self.srv = server(K.AppAnmeldung(self.k), benutzer=True)
      self.addCleanup(self.srv.stoppen)
      self.s = hole(self.srv, "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef", name="Mac Safari"),
                    schl=None)[1]["schluessel"]

   def test_token_protokoll(self):
      from pyalc7t import zugriffe
      self.assertEqual(hole(self.srv, "/api/v1/info", kopf={"User-Agent": "HomeAssistant/2026.12"})[0], 200)
      hole(self.srv, "/api/v1/info", kopf={"User-Agent": "HomeAssistant/2026.12"})
      t = zugriffe.token_zugriffe()
      self.assertEqual(len(t), 1)
      self.assertEqual((t[0]["adresse"], t[0]["programm"], t[0]["anzahl"]), ("127.0.0.1", "HomeAssistant/2026.12", 2))
      with open(zugriffe._pfad(), encoding="utf-8") as f:
         roh = f.read()
      self.assertNotIn(TOKEN, roh)                                        # nie das Token / never the token
      self.assertEqual(os.stat(zugriffe._pfad()).st_mode & 0o777, 0o600)
      for i in range(zugriffe.MAX + 7):                                   # begrenzt / limited
         zugriffe.vermerken("192.168.1.%d" % (i % 250), "Skript %d" % i)
      self.assertEqual(len(zugriffe.token_zugriffe()), zugriffe.MAX)

   def test_api_liste_entziehen_token_neu(self):
      from pyalc7t import kopplung, schnittstellen as S, zugriffe
      hole(self.srv, "/api/v1/info", kopf={"User-Agent": "curl/8"})
      geraet = kopplung.geraet_neu("Werkstatt-Handy")
      self.assertTrue(kopplung.geraet_pruefen(geraet, "192.168.1.77"))
      c, d = hole(self.srv, "/api/v1/zugaenge", schl=self.s)
      self.assertEqual(c, 200, d)
      arten = {(x["art"], x["name"]) for x in d["zugaenge"]}
      self.assertIn(("kopplung", "Werkstatt-Handy"), arten)
      self.assertIn(("sitzung", "Mac Safari"), arten)
      self.assertIn(("token", "curl/8"), arten)
      sitz = next(x for x in d["zugaenge"] if x["art"] == "sitzung")
      self.assertEqual((sitz["benutzer"], sitz["adresse"], sitz["id"]), ("chef", "127.0.0.1", d["eigene"]))
      self.assertEqual(next(x for x in d["zugaenge"] if x["art"] == "kopplung")["adresse"], "192.168.1.77")
      self.assertIn("nie mit dem Token selbst", d["hinweis"])
      # Rechte: Bediener und reiner Token-Zugang sehen die Liste nicht / rights
      sa = hole(self.srv, "/api/v1/anmelden", dict(benutzer="anna", passwort="anna-anna-anna"), schl=None)[1]["schluessel"]
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge", schl=sa)[0], 403)
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge")[0], 403)
      # entziehen / revoke
      kop = next(x for x in d["zugaenge"] if x["art"] == "kopplung")
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge/entziehen", dict(art="kopplung", id=kop["id"]), schl=self.s)[0], 200)
      self.assertFalse(kopplung.geraet_pruefen(geraet))
      anna = next(x for x in hole(self.srv, "/api/v1/zugaenge", schl=self.s)[1]["zugaenge"] if x.get("benutzer") == "anna")
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge/entziehen", dict(art="sitzung", id=anna["id"]), schl=self.s)[0], 200)
      self.assertEqual(hole(self.srv, "/api/v1/ich", schl=sa)[0], 401)
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge/entziehen", dict(art="sitzung", id="gibtsnicht"), schl=self.s)[0], 404)
      # Token neu: erst Rückfrage, dann sofort gültig und gespeichert / new token: question first, then valid + saved
      c, d = hole(self.srv, "/api/v1/zugaenge/token_neu", {}, schl=self.s)
      self.assertEqual((c, d["rueckfrage"]), (400, True))
      self.assertIn("nur EINEN", d["meldung"])
      self.assertEqual(hole(self.srv, "/api/v1/zugaenge/token_neu", dict(bestaetigt=True), schl=self.s)[0], 200)
      neu = self.srv.cfg["token"]
      self.assertNotEqual(neu, TOKEN)
      self.assertEqual(hole(self.srv, "/api/v1/status")[0], 401)          # altes Token tot / old token dead
      self.assertEqual(hole(self.srv, "/api/v1/status", schl=neu)[0], 200)
      self.assertEqual(S.laden()["http"]["token"], neu)
      self.assertEqual(len(zugriffe.token_zugriffe()), 1)                 # nur der neue Zugriff / only the new one
      self.assertTrue(zugriffe.token_zugriffe()[0]["programm"].startswith("Python-urllib"))
      self.assertEqual(hole(self.srv, "/api/v1/ich", schl=self.s)[0], 200)        # Sitzung bleibt / session stays
      c, html = hole(self.srv, "/zugaenge", schl=None)
      self.assertEqual(c, 200); self.assertIn(b"zugaenge/token_neu", html)

   def test_dialog_alle_zugaenge(self):
      from PySide6 import QtWidgets
      from pyalc7t import schnittstellendialog as SD, kopplung, schnittstellen as S, zugriffe
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      zugriffe.vermerken("192.168.1.9", "IP-Symcon")
      kopplung.geraet_neu("Lager-Handy")
      g = SD.GekoppelteHandys(None, self.k)
      self.assertEqual(g.windowTitle(), "Zugänge und Handys")
      zugang = {x["name"]: x["zugang"] for x in g.liste}
      self.assertEqual(zugang["IP-Symcon"], "mit Zugangsschlüssel (Token)")
      self.assertEqual(zugang["Lager-Handy"], "per Code gekoppelt (wie Token)")
      self.assertTrue(zugang["Mac Safari"].startswith("angemeldet (Benutzer chef)"))
      g.tab.selectRow([x["name"] for x in g.liste].index("IP-Symcon"))
      neu = g.widerrufen(frage=False)                                     # Token-Zeile → neues Token
      self.assertTrue(neu and S.laden()["http"]["token"] == neu)
      self.assertNotIn("IP-Symcon", [x["name"] for x in g.liste])
      g.tab.selectRow([x["name"] for x in g.liste].index("Lager-Handy"))
      g.widerrufen(frage=False)
      self.assertNotIn("Lager-Handy", [x["name"] for x in g.liste])
      g.deleteLater()


# =========================================================================== A5 eigene Webadresse / own web address
class A5_Webadresse(unittest.TestCase):
   def test_adressen(self):
      from pyalc7t import kopplung
      w = kopplung.webadressen(dict(an=True, heimnetz=False, port=8700))
      self.assertEqual((w["adressen"], w["nur_lokal"]), (["http://127.0.0.1:8700/"], True))
      w = kopplung.webadressen(dict(an=True, heimnetz=True, port=8700), ["192.168.102.128", "10.0.0.5", "fe80::1", "mac.local"])
      self.assertEqual(w["adressen"], ["http://192.168.102.128:8700/", "http://10.0.0.5:8700/", "http://mac.local:8700/",
                                       "http://127.0.0.1:8700/"])
      self.assertFalse(w["nur_lokal"])
      # B10: HTTPS hat einen eigenen Port (Vorgabe 8658), bei „beides“ folgen die http-Adressen
      # B10: HTTPS has its own port (default 8658), with "both" the http addresses follow
      self.assertEqual(kopplung.webadressen(dict(heimnetz=True, https=True), [])["adressen"],
                       ["https://127.0.0.1:8658/", "http://127.0.0.1:8657/"])
      echt = kopplung.webadressen(dict(an=True, heimnetz=True))            # echte Ermittlung, nichts gesendet
      self.assertEqual(echt["adressen"][-1], "http://127.0.0.1:8657/")

   def test_reiter_http(self):
      from PySide6 import QtGui, QtWidgets
      from pyalc7t import schnittstellendialog as SD, schnittstellen as S
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

      class Schn(object):
         verwaltung = None
         def text(self): return "aus"
         def starten(self, c): return []
      class Alc(object):
         schnittstellen = Schn(); geraete = []; kanaele = {}
      geoeffnet = []
      alt = QtGui.QDesktopServices.openUrl
      QtGui.QDesktopServices.openUrl = staticmethod(lambda u: geoeffnet.append(u.toString()))
      self.addCleanup(lambda: setattr(QtGui.QDesktopServices, "openUrl", staticmethod(alt)))
      d = SD.SchnittstellenDialog(Alc())
      self.assertIn("erst nach „Speichern“", d.findChild(QtWidgets.QLabel, "h_benutzer_hinweis").text())
      self.assertEqual(d.findChild(QtWidgets.QPushButton, "k_zugaenge").text(), "Zugänge und Handys …")
      self.assertTrue(all(a.startswith("http://127.0.0.1:") for a in d.adressen))      # Heimnetz aus → nur lokal
      texte = [l.text() for l in d.adr_gruppe.findChildren(QtWidgets.QLabel)]
      self.assertTrue(any("Nur auf diesem Rechner" in t for t in texte), texte)
      self.assertEqual(geoeffnet, [])                                     # nichts von selbst geöffnet
      d.cfg["http"].update(an=True, heimnetz=True, port=8657)
      d._adressen_zeigen(["192.168.102.128", "mac.local"])
      self.assertEqual(d.adressen[0], "http://192.168.102.128:8657/")
      knoepfe = d.adressknoepfe("adr_oeffnen")
      self.assertEqual(len(knoepfe), 3)
      knoepfe[0].click()
      self.assertEqual(geoeffnet, ["http://192.168.102.128:8657/"])
      d.adressknoepfe("adr_kopieren")[1].click()
      self.assertEqual(QtWidgets.QApplication.clipboard().text(), "http://mac.local:8657/")
      self.assertIn("kopiert", d.status.text())
      d.close()

   def test_statuszeile(self):
      srv = server(None)
      self.addCleanup(srv.stoppen)
      self.assertTrue(srv.adresse().startswith("http://127.0.0.1:"))
      srv.cfg["heimnetz"] = True                     # nur Anzeige; lauscht weiter auf 127.0.0.1 / display only
      self.assertIn("(auch im Heimnetz)", srv.adresse())


if __name__ == "__main__":
   unittest.main()
