# -*- coding: utf-8 -*-
# Mac-App 0.8.6: Android-App per Codescan verbinden – Einmal-Kopplungscode (10 min, einmal), DataMatrix-Inhalt
# AWV1:<adressen>:<port>:<code>, Einlösen über POST /api/v1/koppeln, gekoppelte Handys widerrufen.
# HTTP nur 127.0.0.1 (Heimnetz-Schalter wird nach dem Binden nur in der Konfiguration gesetzt).
# 0.8.6: pair the Android app by code – one-time code, redeem via POST /api/v1/koppeln, revoke. Loopback only.
import json, os, sys, tempfile, time, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-086-kopplung"


def hole(srv, pfad, daten=None, schl=TOKEN):
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                              method="POST" if body is not None else "GET")
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   try:
      with urllib.request.urlopen(r, timeout=10) as a:
         return a.status, json.loads(a.read())
   except urllib.error.HTTPError as x:
      return x.code, json.loads(x.read() or b"{}")


def server(einrichtung=None, heimnetz=True):
   from pyalc7t import httpdienst as H, zustand as Z
   z = Z.Zustand()
   z.setzen([], {})
   cfg = dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, heimnetz=False)
   srv = H.Server(z, cfg, einrichtung)
   srv.starten()
   srv.cfg["heimnetz"] = heimnetz             # erst nach dem Binden: lauscht weiter nur auf 127.0.0.1
   return srv


class A_Logik(unittest.TestCase):
   def setUp(self):
      from pyalc7t import kopplung as KP
      KP._OFFEN.clear(); KP._FEHL.clear()

   def test_code_einmal_und_ablauf(self):
      from pyalc7t import kopplung as KP
      k = KP.code_neu(8657, "anna", adr=["192.168.1.5", "rechner.local"])
      self.assertEqual(KP.zerlegen(k["inhalt"]), (["192.168.1.5", "rechner.local"], 8657, k["code"]))
      self.assertTrue(k["inhalt"].startswith("AWV1:192.168.1.5,rechner.local:8657:"))
      self.assertEqual(len(k["code"]), 10)
      self.assertNotIn(TOKEN, k["inhalt"])
      self.assertEqual(KP.einloesen(k["code"].lower(), "192.168.1.9")["benutzer"], "anna")
      with self.assertRaises(ValueError):                        # nur einmal / single use
         KP.einloesen(k["code"], "192.168.1.9")
      k2 = KP.code_neu(8657, adr=[])
      KP._OFFEN[KP._h(k2["code"])]["ablauf"] = time.time() - 1   # abgelaufen / expired
      with self.assertRaises(ValueError):
         KP.einloesen(k2["code"], "192.168.1.8")
      self.assertIsNone(KP.zerlegen("AW:12"))
      self.assertIsNone(KP.zerlegen("AWV1:x:port:y"))

   def test_bremse(self):
      from pyalc7t import kopplung as KP
      for _ in range(5):
         with self.assertRaises(ValueError):
            KP.einloesen("FALSCH1234", "192.168.1.7")
      k = KP.code_neu(8657, adr=[])
      with self.assertRaises(PermissionError):
         KP.einloesen(k["code"], "192.168.1.7")
      self.assertEqual(KP.einloesen(k["code"], "192.168.1.6")["benutzer"], "")   # andere Adresse geht

   def test_verfuegbar_und_datamatrix(self):
      from pyalc7t import kopplung as KP, datamatrix_mini as DM
      self.assertFalse(KP.verfuegbar(dict(an=True, heimnetz=False))[0])
      self.assertFalse(KP.verfuegbar(dict(an=False, heimnetz=True))[0])
      self.assertTrue(KP.verfuegbar(dict(an=True, heimnetz=True))[0])
      inhalt = "AWV1:192.168.102.128,192.168.178.20,192.168.0.10,mein-langer-rechnername.local:65535:ABCDEFGHJK"
      self.assertLessEqual(len(DM.matrix(inhalt)), 48)
      self.assertIn("<svg", KP.svg(inhalt))
      for a in KP.adressen():
         self.assertTrue(a.endswith(".local") or KP._privat(a), a)

   def test_geraeteschluessel(self):
      from pyalc7t import kopplung as KP
      s = KP.geraet_neu("Pixel")
      self.assertTrue(KP.geraet_pruefen(s))
      self.assertFalse(KP.geraet_pruefen(s + "x"))
      g = [x for x in KP.geraete() if x["name"] == "Pixel"][0]
      self.assertNotIn("hash", g)
      self.assertTrue(KP.widerrufen(g["id"]))
      self.assertFalse(KP.geraet_pruefen(s))


class B_Http(unittest.TestCase):
   def setUp(self):
      from pyalc7t import kopplung as KP
      KP._OFFEN.clear(); KP._FEHL.clear()

   def test_ohne_benutzer(self):
      """Code aus dem Programm (ohne Benutzer) → eigener Geräteschlüssel mit den Rechten des Tokens."""
      from pyalc7t import kopplung as KP
      srv = server()
      self.addCleanup(srv.stoppen)
      k = KP.code_neu(srv.port(), adr=["127.0.0.1"])
      self.assertEqual(hole(srv, "/api/v1/koppeln", dict(code="FALSCH0000"), schl=None)[0], 403)
      c, d = hole(srv, "/api/v1/koppeln", dict(code=k["code"], name="Pixel 9"), schl=None)
      self.assertEqual(c, 200, d)
      self.assertEqual(d["modus"], "token")
      self.assertNotEqual(d["schluessel"], TOKEN)
      self.assertEqual(hole(srv, "/api/v1/info", schl=d["schluessel"])[0], 200)
      self.assertEqual(hole(srv, "/api/v1/koppeln", dict(code=k["code"]), schl=None)[0], 403)   # einmal
      g = [x for x in KP.geraete() if x["name"] == "Pixel 9"][0]
      KP.widerrufen(g["id"])
      self.assertEqual(hole(srv, "/api/v1/info", schl=d["schluessel"])[0], 401)
      self.assertEqual(hole(srv, "/api/v1/koppeln", schl=None)[0], 405)

   def test_mit_benutzer(self):
      """Code auf /konto bzw. in der Benutzerverwaltung → dauerhafte, widerrufbare Sitzung des Benutzers."""
      from pyalc7t import konto as K, kopplung as KP
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      k.benutzer_anlegen("anna", "anna-anna-anna", "betrachter")
      srv = server(K.AppAnmeldung(k))
      self.addCleanup(srv.stoppen)
      v = hole(srv, "/api/v1/anmelden", dict(benutzer="mathias", passwort="geheim-geheim"), schl=None)[1]["schluessel"]
      a = hole(srv, "/api/v1/anmelden", dict(benutzer="anna", passwort="anna-anna-anna"), schl=None)[1]["schluessel"]
      # Token darf keinen Code für sich holen (kein Benutzer) / token has no user
      self.assertEqual(hole(srv, "/api/v1/ich/kopplung", {})[0], 403)
      c, d = hole(srv, "/api/v1/ich/kopplung", {}, schl=a)
      self.assertEqual(c, 200, d)
      self.assertEqual(d["benutzer"], "anna")
      self.assertIn("<svg", d["svg"])
      self.assertEqual(KP.zerlegen(d["inhalt"])[1], srv.port())
      self.assertNotIn(TOKEN, d["inhalt"])
      # Betrachterin darf keine Codes für andere / viewer may not create codes for others
      self.assertEqual(hole(srv, "/api/v1/benutzer/kopplung", dict(name="mathias"), schl=a)[0], 403)
      c, r = hole(srv, "/api/v1/koppeln", dict(code=d["code"], name="Annas Handy"), schl=None)
      self.assertEqual((c, r["modus"], r["benutzer"]), (200, "benutzer", "anna"), r)
      c, ich = hole(srv, "/api/v1/ich", schl=r["schluessel"])
      self.assertEqual((c, ich["name"]), (200, "anna"))
      # Verwalter: Code für anna, Liste, widerrufen / admin: code for anna, list, revoke
      c, d2 = hole(srv, "/api/v1/benutzer/kopplung", dict(name="anna"), schl=v)
      self.assertEqual((c, d2["benutzer"]), (200, "anna"))
      self.assertEqual(hole(srv, "/api/v1/benutzer/kopplung", dict(name="niemand"), schl=v)[0], 404)
      s = hole(srv, "/api/v1/benutzer/sitzungen", schl=v)[1]["sitzungen"]
      gek = [x for x in s if x.get("gekoppelt")]
      self.assertEqual([(x["benutzer"], x["name"]) for x in gek], [("anna", "Annas Handy (per Code gekoppelt)")])
      self.assertTrue(gek[0]["dauerhaft"])
      self.assertEqual(hole(srv, "/api/v1/benutzer/widerrufen", dict(id=gek[0]["id"]), schl=v)[0], 200)
      self.assertEqual(hole(srv, "/api/v1/ich", schl=r["schluessel"])[0], 401)

   def test_nicht_verfuegbar(self):
      from pyalc7t import konto as K
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      srv = server(K.AppAnmeldung(k), heimnetz=False)
      self.addCleanup(srv.stoppen)
      v = hole(srv, "/api/v1/anmelden", dict(benutzer="mathias", passwort="geheim-geheim"), schl=None)[1]["schluessel"]
      c, d = hole(srv, "/api/v1/ich/kopplung", {}, schl=v)
      self.assertEqual(c, 409)
      self.assertIn("Heimnetz", d["meldung"])
      # Code für Benutzer, aber Anmeldung aus → klare Meldung / user code while sign-in is off
      from pyalc7t import kopplung as KP
      srv2 = server(None)
      self.addCleanup(srv2.stoppen)
      kk = KP.code_neu(srv2.port(), "mathias", adr=[])
      c, d = hole(srv2, "/api/v1/koppeln", dict(code=kk["code"]), schl=None)
      self.assertEqual(c, 409)
      self.assertIn("Benutzeranmeldung", d["meldung"])

   def test_konto_seite(self):
      from pyalc7t import webseiten as W
      # Mac-App 0.9.3.1: Texte setzt ausliefern() aus dem Katalog / texts are filled by ausliefern() from the catalogue
      self.assertIn("Handy per Code verbinden", W.ausliefern(W.KONTO, "de").decode("utf-8"))
      self.assertIn("benutzer/kopplung", W.KONTO)
      # Mac-App 0.9.3: gekoppelte Handys stehen jetzt mit allen Zugängen auf /zugaenge / now on /zugaenge
      self.assertIn('href="/zugaenge"', W.KONTO)
      self.assertIn("Gekoppelte Handys", W.ausliefern(W.ZUGAENGE, "de").decode("utf-8"))


class C_Dialog(unittest.TestCase):
   """Anzeige und Widerruf im Programm (offscreen, ohne Fenster des Hauptprogramms). / dialogs, offscreen."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def test_anzeige_und_widerruf(self):
      from pyalc7t import kopplung as KP, schnittstellendialog as SD, konto as K
      k = KP.code_neu(8657, "anna", adr=["192.168.1.5"])
      d = SD.KopplungAnzeige(k)
      self.assertFalse(d.bild.pixmap().isNull())
      self.assertIn("min gültig", d.rest.text())
      d.ende = time.time() - 1
      d._takt()
      self.assertIn("Abgelaufen", d.rest.text())
      d.deleteLater()
      # nicht verfügbar → Hinweis statt Code (HTTP im Scratch-HOME aus) / not available → hint
      from PySide6 import QtWidgets
      gezeigt = []
      alt = QtWidgets.QMessageBox.information
      QtWidgets.QMessageBox.information = staticmethod(lambda *a, **kw: gezeigt.append(a[2]))
      try:
         self.assertIsNone(SD.kopplung_zeigen(None, ""))
      finally:
         QtWidgets.QMessageBox.information = alt
      self.assertTrue(gezeigt and "HTTP" in gezeigt[0], gezeigt)
      # Liste: Geräteschlüssel und gekoppelte Sitzung, widerrufen / list and revoke
      ko = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      ko.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      ko.benutzer_anlegen("anna", "anna-anna-anna", "bediener")
      ko.sitzung_gekoppelt("anna", "Annas Handy (per Code gekoppelt)")
      s = KP.geraet_neu("Werkstatt-Handy")
      g = SD.GekoppelteHandys(None, ko)
      namen = [x["name"] for x in g.liste]
      self.assertIn("Werkstatt-Handy", namen)
      self.assertIn("Annas Handy (per Code gekoppelt)", namen)
      for name in ("Werkstatt-Handy", "Annas Handy (per Code gekoppelt)"):
         g.tab.selectRow([x["name"] for x in g.liste].index(name))
         g.widerrufen(frage=False)
      self.assertFalse(KP.geraet_pruefen(s))
      self.assertFalse([x for x in ko.sitzungen() if x.get("gekoppelt")])
      g.deleteLater()


if __name__ == "__main__":
   unittest.main()
