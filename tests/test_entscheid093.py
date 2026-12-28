# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Umsetzung der Entscheidungen zu den offenen Fragen aus Bericht_0.9.3 (27.12.2026):
#  3  neue Einfach-Konten bekommen die Ladelotsen-Meldungen ab Werk (bestehende Konten unverändert),
#  5  Rolle „Einfach“: Spannungs-WARNUNG sperrt den Start (409 code „spannung_warnung“, „Verwalter fragen“),
#  6  Flachkopf-Hinweis schon beim Schritt „Akku einlegen“ (Dienst, Webseite, App, Desktop-Lotse),
#  9  eigener Stopp → Mitteilung „gestoppt“ statt Fehler,
# 13  „SD-Karte schonen“: Einspielen gesperrt, Grund sichtbar,
# 14  Einspielen vormerken, solange Ladevorgänge laufen; startet selbsttätig, abbrechbar,
# 15  Rollennamen übersetzt (API, Desktop),
# 17  Gruppentitel im Mac-Stil über dem Kasten,
# 23  Ladelexikon mit Download-Zeile auf Seite 1.
# (7 und 8 prüft test_flachkopf093.) Nur Emulator-freie Attrappen, eigenes HOME, offscreen, nur 127.0.0.1.
# 0.9.3: implementing the decisions on the open questions (see above). Stand-ins only, own HOME, offscreen, loopback.
import json, os, shutil, sys, tempfile, time, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_einfach093 import (hole, akku_anlegen, kanal, geraet, Attrappe, neues_konto, server, anmelden,  # noqa: E402
                             plaene_leeren)

SRC = os.path.join(WURZEL, "src", "pyalc7t")


def _lesen(*teile):
   with open(os.path.join(*teile), encoding="utf-8") as f:
      return f.read()


# =========================================================================== 3: Meldungen ab Werk
class A_MeldungenAbWerk(unittest.TestCase):
   def test_einfach_neu_mit_lotse_bestand_unveraendert(self):
      """Neue Einfach-Konten: fertig, fehler, lotse; andere Rollen wie bisher; Bestand bleibt.
      new simple accounts: done, failed, pilot; other roles as before; existing accounts unchanged."""
      from pyalc7t import konto as K
      k = neues_konto()
      self.assertTrue(k.oeffentlich("anna")["meldungen"]["lotse"])
      self.assertFalse(k.oeffentlich("bert")["meldungen"]["lotse"])
      self.assertFalse(k.oeffentlich("chef")["meldungen"]["lotse"])
      # bestehendes Einfach-Konto aus der Datei (alte Vorgabe ohne lotse) bleibt / existing account stays
      pfad = os.path.join(tempfile.mkdtemp(), "Konto.json")
      alt = K.Konto._neu("otto", K.hash_bilden("otto-otto-otto"), "betrachter")
      alt.update(rolle="einfach", meldungen=dict(K.MELDUNGEN_STANDARD))
      with open(pfad, "w", encoding="utf-8") as f:
         json.dump(dict(benutzer=[alt], sitzungen=[], einrichtung_fertig=True), f)
      self.assertFalse(K.Konto(pfad).oeffentlich("otto")["meldungen"]["lotse"])
      # Rollenwechsel ändert die Meldungen nicht / changing the role does not change the notifications
      k.benutzer_aendern("bert", rolle="einfach")
      self.assertFalse(k.oeffentlich("bert")["meldungen"]["lotse"])


# =========================================================================== 5 + 6: Einfach-Start, Flachkopf-Hinweis
class B_EinfachUndLotse(unittest.TestCase):
   def setUp(self):
      from pyalc7t import zustand as Z, flachkopf as FK
      plaene_leeren()
      akku_anlegen("E1"); akku_anlegen("E2")
      FK.akku_setzen("E1", 1); FK.akku_setzen("E2", None); FK.vergessen()
      self.k = neues_konto()
      self.z = Z.Zustand(); self.z.setzen([geraet(kanal(1), kanal(2))], {})
      self.q = Attrappe(); self.z.lotse = self.q
      self.srv = server(self.k, self.z)
      self.addCleanup(self.srv.stoppen)
      self.addCleanup(plaene_leeren)
      self.anna = anmelden(self.srv, "anna")
      self.bert = anmelden(self.srv, "bert")

   def test_warnung_sperrt_nur_einfach(self):
      """Warnung (ziemlich leer) sperrt bei Einfach – einfach/start UND lotse/start –, Bediener nur gewarnt.
      a warning blocks for simple users – einfach/start AND lotse/start –, operators are only warned."""
      self.q.u = 0.5                                         # NiMH 1 Zelle: „ziemlich leer“ → Warnung
      c, d = hole(self.srv, "/api/v1/einfach/start", dict(akku="E2", geraet="g1", kanal=1), schl=self.anna)
      self.assertEqual((c, d["code"], d["spannung_stufe"]), (409, "spannung_warnung", "warnung"), d)
      self.assertIn("bitte einen Verwalter fragen", d["meldung"])
      self.assertIn("ziemlich leer", d["meldung"])
      c, d = hole(self.srv, "/api/v1/einfach/start?lang=en", dict(akku="E2", geraet="g1", kanal=1), schl=self.anna)
      self.assertEqual((c, d["code"]), (409, "spannung_warnung"))
      self.assertIn("please ask an administrator", d["meldung"])
      self.assertIn("Battery is fairly empty (0.5 V per cell).", d["meldung"])         # Grund englisch / reason EN
      c, d = hole(self.srv, "/api/v1/lotse/start", dict(akku="E2", zweck="voll", geraet="g1", kanal=1, bestaetigt=True),
                  schl=self.anna)
      self.assertEqual((c, d.get("code")), (409, "spannung_warnung"), d)
      self.assertEqual(self.q.starts, [])
      # Fehler bleibt „spannung“ / an error stays "spannung"
      self.q.u = 0.0
      c, d = hole(self.srv, "/api/v1/einfach/start", dict(akku="E2", geraet="g1", kanal=1), schl=self.anna)
      self.assertEqual((c, d["code"]), (409, "spannung"))
      # Bediener: Warnung sperrt nicht / operator: a warning does not block
      self.q.u = 0.5
      c, d = hole(self.srv, "/api/v1/lotse/start", dict(akku="E2", zweck="voll", geraet="g1", kanal=1, bestaetigt=True),
                  schl=self.bert)
      self.assertEqual(c, 200, d)
      self.assertEqual([s["nummer"] for s in self.q.starts], ["E2"])
      # Einfach mit passender Spannung startet / simple user with a fitting voltage starts
      plaene_leeren(); self.q.u = 1.3
      c, d = hole(self.srv, "/api/v1/einfach/start", dict(akku="E1", geraet="g1", kanal=2), schl=self.anna)
      self.assertEqual(c, 200, d)

   def test_flachkopf_hinweis_beim_einlegen(self):
      """einfach/vorschlag und lotse/vorschlag liefern den Hinweis nur bei Flachkopf, DE und EN.
      both suggestions carry the hint only for flat top, DE and EN."""
      c, v = hole(self.srv, "/api/v1/einfach/vorschlag?akku=E1", schl=self.anna)
      self.assertEqual(c, 200, v)
      self.assertIn("Flachkopf-Zelle", v["flachkopf_hinweis"])
      self.assertIn("beim Einlegen", v["flachkopf_hinweis"])
      self.assertEqual(hole(self.srv, "/api/v1/einfach/vorschlag?akku=E2", schl=self.anna)[1]["flachkopf_hinweis"], "")
      v = hole(self.srv, "/api/v1/einfach/vorschlag?akku=E1&lang=en", schl=self.anna)[1]
      self.assertIn("Flat-top cell", v["flachkopf_hinweis"])
      c, v = hole(self.srv, "/api/v1/lotse/vorschlag?akku=E1&zweck=voll", schl=self.bert)
      self.assertEqual(c, 200, v)
      self.assertIn("Flachkopf-Zelle", v["flachkopf_hinweis"])
      self.assertEqual(hole(self.srv, "/api/v1/lotse/vorschlag?akku=E2&zweck=voll", schl=self.bert)[1]
                       ["flachkopf_hinweis"], "")

   def test_oberflaechen_zeigen_hinweis(self):
      """Webseite (Lotse, Einfach), App (Lotse, Einfach) und Desktop-Lotse werten das Feld aus.
      web page, app and desktop pilot use the field."""
      from pyalc7t import webseiten as W
      self.assertIn("E.flachkopf_hinweis", W.LOTSE)
      self.assertIn('id="k_fk"', W.EINFACH)
      self.assertIn("V.flachkopf_hinweis", W.EINFACH)
      app = os.path.join(WURZEL, "android", "src", "de", "herbers", "akkuwerkzeug")
      self.assertIn('"flachkopf_hinweis"', _lesen(app, "MainActivity.java"))
      self.assertIn('"flachkopf_hinweis"', _lesen(app, "EinfachSeite.java"))
      self.assertIn("einlegen_hinweis", _lesen(SRC, "lotse_dialog.py"))


class B2_DesktopLotse(unittest.TestCase):
   def test_desktop_lotse_zeigt_hinweis(self):
      """Desktop-Ladelotse: Hinweis im Kasten „Einlegen“ nur bei Flachkopf. / desktop pilot: hint only for flat top."""
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])   # noqa: F841
      from pyalc7t import lotse_dialog as LD, flachkopf as FK
      from test_flachkopf093 import _konfig
      _konfig()
      akku_anlegen("D1"); akku_anlegen("D2"); FK.akku_setzen("D1", 1); FK.vergessen()
      self.assertIn("Flachkopf", FK.einlegen_hinweis("D1", "de"))
      self.assertEqual(FK.einlegen_hinweis("D2", "de"), "")
      try:
         d = LD.LotseDialog(None)
      except (TypeError, AttributeError) as x:
         self.skipTest("Dialog braucht Programmfenster: %s" % x)
      self.addCleanup(d.close)
      self.assertFalse(d.fk_text.isVisibleTo(d))
      self.assertEqual(d.fk_text.text(), "")


# =========================================================================== 9: gestoppt statt Fehler
class C_Gestoppt(unittest.TestCase):
   def setUp(self):
      from pyalc7t import ereignisse as E
      E.leeren()

   def _bild(self, code, akku="7"):
      from pyalc7t import zustand as Z
      return {"geraete": [dict(id="g1", name="ALC", kanaele=[dict(Z.kanal_leer(1), statuscode=code, akku=akku)])]}

   def test_eigener_stopp_ist_gestoppt(self):
      """Abbruch ohne Fertigmeldung: Fehler; nach eigenem Stopp „gestoppt“ (Art fertig), Marke wird verbraucht.
      abort without finish: error; after an own stop "stopped" (kind fertig), the mark is consumed."""
      from pyalc7t import ereignisse as E, zustand as Z
      z = Z.Zustand()
      b = E.Beobachter(z)
      b.verarbeiten(self._bild(2)); b.verarbeiten(self._bild(1))
      e = E.liste(0)["ereignisse"]
      self.assertEqual([x["art"] for x in e], ["fehler"])
      self.assertIn("abgebrochen", e[0]["text"])
      # eigener Stopp über zustand.ausfuehren (Webseite/App/MQTT/Lotse) / own stop via zustand.ausfuehren
      b.verarbeiten(self._bild(2))                         # Kanal läuft / channel runs
      z.setzen([geraet(kanal(1, 2, "7"))], {})
      z.befehl = lambda gid, nr, aktion: (True, "Stopp gesendet")
      self.assertEqual(z.ausfuehren("g1", 1, "stopp", erlaubt=True), (True, "Stopp gesendet"))
      b.verarbeiten(self._bild(1))
      e = E.liste(0)["ereignisse"]
      self.assertEqual([x["art"] for x in e], ["fehler", "fertig"])
      self.assertIn("gestoppt", e[1]["text"]); self.assertNotIn("abgebrochen", e[1]["text"])
      self.assertIn("stopped", E.liste(0, englisch=True)["ereignisse"][1]["text"])
      # Marke verbraucht: nächster Abbruch wieder Fehler / mark consumed: the next abort is an error again
      time.sleep(0.01); E.leeren()
      b.verarbeiten(self._bild(2)); b.verarbeiten(self._bild(1))
      self.assertEqual([x["art"] for x in E.liste(0)["ereignisse"]], ["fehler"])

   def test_alte_marke_verfaellt(self):
      """Marke zu alt oder ein neuer Lauf dazwischen → wieder Fehler. / stale mark or new run → error again."""
      from pyalc7t import ereignisse as E, zustand as Z
      b = E.Beobachter(Z.Zustand())
      b.verarbeiten(self._bild(1))
      E.stopp_merken("g1", 1)
      b.verarbeiten(self._bild(2))                         # neuer Lauf verwirft die Marke / new run drops the mark
      b.verarbeiten(self._bild(1))
      self.assertEqual([x["art"] for x in E.liste(0)["ereignisse"]], ["fehler"])
      E.leeren()
      alt = E.STOPP_FRIST_S
      self.addCleanup(setattr, E, "STOPP_FRIST_S", alt)
      b.verarbeiten(self._bild(2))
      E.stopp_merken("g1", 1); E.STOPP_FRIST_S = -1        # schon abgelaufen / already expired
      b.verarbeiten(self._bild(1))
      self.assertEqual([x["art"] for x in E.liste(0)["ereignisse"]], ["fehler"])

   def test_programm_knopf_merkt_stopp(self):
      """Desktop: do_stop merkt den Stopp (Kanal des Geräts g<nr>). / desktop: do_stop remembers the stop."""
      q = _lesen(SRC, "alckanal.py")
      i = q.index("def do_stop(")
      self.assertIn("ereignisse.stopp_merken(", q[i:i + 1200])


# =========================================================================== 13 + 14: Pi-Einspielen
class D_PiEinspielen(unittest.TestCase):
   def setUp(self):
      from pyalc7t import piaktualisierung as PA, signatur as SG, einrichtung as E
      from test_piupdate093 import TESTSCHLUESSEL, TEST_PK
      self.PA, self.SG, self.E = PA, SG, E
      self.d = tempfile.mkdtemp(prefix="entscheid-pi-")
      self.helfer = os.path.join(self.d, "aktualisieren")
      open(self.helfer, "w").close()
      os.environ["AKKUWERKZEUG_AKTUALISIEREN"] = self.helfer
      os.environ["AKKUWERKZEUG_AKTUALISIERUNG_ORDNER"] = os.path.join(self.d, "eingang")
      self.e = E.Einrichtung(os.path.join(self.d, "Dienst.toml"))
      self.e.pi_orte = PA.Orte(self.d)
      self.alt = SG.OEFFENTLICHER_SCHLUESSEL
      SG.OEFFENTLICHER_SCHLUESSEL = TEST_PK
      import io
      roh = SG.paket_bauen(TESTSCHLUESSEL, dict(paket="akkuwerkzeug", nutzlast="deb", plattform="pi",
                                                version="99.0.0"), b"deb")
      self.assertTrue(self.e.aktualisierung_annehmen(io.BytesIO(roh), len(roh))["ok"])
      self.belegt = ["ALC 7000 · 1"]
      self.e.belegt = lambda: list(self.belegt)

   def tearDown(self):
      self.SG.OEFFENTLICHER_SCHLUESSEL = self.alt
      os.environ.pop("AKKUWERKZEUG_AKTUALISIEREN", None)
      os.environ.pop("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER", None)
      shutil.rmtree(self.d, ignore_errors=True)

   def _auftrag(self):
      return os.path.exists(os.path.join(self.e.aktualisierung_ordner(), "auftrag.json"))

   def test_vormerken_und_selbst_starten(self):
      """Laufende Vorgänge → vorgemerkt (kein Auftrag); frei + Ruhezeit → Auftrag; Vormerkung weg.
      running processes → queued (no order); free + quiet time → order; queue entry gone."""
      r = self.e.aktualisierung_einspielen("chef")
      self.assertTrue(r["vorgemerkt"]); self.assertIn("Vorgemerkt", r["meldung"]); self.assertFalse(self._auftrag())
      st = self.e.aktualisierung_stand()
      self.assertEqual((st["vorgemerkt"]["version"], st["vorgemerkt"]["wer"], st["belegt"]), ("99.0.0", "chef", self.belegt))
      self.assertFalse(self.e.vormerkung_tick(jetzt=1000.0))            # noch belegt / still busy
      self.belegt = []
      self.assertFalse(self.e.vormerkung_tick(jetzt=1000.0))            # Ruhezeit beginnt / quiet time starts
      self.assertFalse(self.e.vormerkung_tick(jetzt=1000.0 + self.E.VORMERKUNG_RUHE_S - 1))
      self.assertFalse(self._auftrag())
      self.belegt = ["X · 2"]                                           # wieder belegt → Ruhezeit von vorn
      self.assertFalse(self.e.vormerkung_tick(jetzt=1100.0))
      self.belegt = []
      self.assertFalse(self.e.vormerkung_tick(jetzt=1101.0))
      self.assertTrue(self.e.vormerkung_tick(jetzt=1101.0 + self.E.VORMERKUNG_RUHE_S))
      self.assertTrue(self._auftrag())
      self.assertIsNone(self.e.aktualisierung_stand()["vorgemerkt"])
      with open(os.path.join(self.e.aktualisierung_ordner(), "auftrag.json"), encoding="utf-8") as f:
         a = json.load(f)
      self.assertEqual((a["art"], a["version"]), ("einspielen", "99.0.0"))
      self.assertIn("vorgemerkt", a["wer"])

   def test_frei_sofort_wie_bisher(self):
      """Alle Kanäle frei → Auftrag sofort (wie bisher). / all free → order right away (as before)."""
      self.belegt = []
      r = self.e.aktualisierung_einspielen("chef")
      self.assertFalse(r.get("vorgemerkt")); self.assertTrue(self._auftrag())

   def test_abbrechen_verwerfen_verfallen(self):
      """Vormerkung aufheben; Verwerfen entfernt sie mit; fehlt die Datei, verfällt sie.
      cancel; discarding removes it too; if the file is gone it lapses."""
      self.e.aktualisierung_einspielen("chef")
      self.assertIn("aufgehoben", self.e.vormerkung_abbrechen()["meldung"])
      self.assertIsNone(self.e.vormerkung())
      self.assertIn("nichts vorgemerkt", self.e.vormerkung_abbrechen()["meldung"])
      self.e.aktualisierung_einspielen("chef")
      self.e.aktualisierung_verwerfen()
      self.assertIsNone(self.e.vormerkung())
      self.e.vormerkung_tick(jetzt=0.0)
      self.assertFalse(self._auftrag())

   def test_sd_schonen_gesperrt_mit_grund(self):
      """„SD-Karte schonen“: Einspielen gesperrt mit Katalogtext (DE/EN), auch eine Vormerkung zeigt den Grund.
      SD protection: installing blocked with a catalogue text, a queued install shows the reason too."""
      self.e.aktualisierung_einspielen("chef")                          # vorgemerkt, solange belegt
      os.makedirs(os.path.join(self.d, "proc"))
      with open(os.path.join(self.d, "proc", "mounts"), "w") as f:
         f.write("overlay / overlay rw 0 0\n")
      self.belegt = []
      self.e.vormerkung_tick(jetzt=0.0)
      self.assertFalse(self.e.vormerkung_tick(jetzt=1000.0))
      v = self.e.aktualisierung_stand()["vorgemerkt"]
      self.assertIn("SD-Karte schonen", v["fehler"])
      self.assertFalse(self._auftrag())
      with self.assertRaises(ValueError) as c:
         self.e.aktualisierung_einspielen("chef")
      self.assertIn("SD-Karte schonen", str(c.exception)); self.assertNotIn("SD protection", str(c.exception))
      with self.assertRaises(ValueError) as c:
         self.e.aktualisierung_einspielen("chef", "en")
      self.assertIn("Protect the SD card", str(c.exception))
      self.assertTrue(self.e.aktualisierung_stand()["nur_lesen"])

   def test_belegte_kanaele_und_oberflaeche(self):
      """belegte_kanaele aus dem Zustandsbild; Webseite: Knopf gesperrt mit Grund, Vormerkung mit Abbrechen.
      busy channels from the snapshot; web page: button disabled with reason, queued install with cancel."""
      bild = {"geraete": [geraet(kanal(1, 2, "A"), kanal(2, 1), kanal(3, 4, "B"), kanal(4, 5))]}
      self.assertEqual(self.E.belegte_kanaele(bild), ["ALC 7000 Expert · 1", "ALC 7000 Expert · 3"])
      self.assertEqual(self.E.belegte_kanaele({}), [])
      from pyalc7t import webseiten as W
      seite = W.EINRICHTUNG if hasattr(W, "EINRICHTUNG") else _lesen(SRC, "webseiten.py")
      for teil in ('piupd.einspielen_gesperrt', 'st.nur_lesen || !!vm', "vormerkung_abbrechen", "piupd.frage_vormerken"):
         self.assertIn(teil, seite)
      q = _lesen(SRC, "httpdienst.py")
      self.assertIn('["aktualisierung", "vormerkung_abbrechen"]', q)
      self.assertIn("e.vormerkung_tick()", _lesen(SRC, "dienst.py"))


# =========================================================================== 15: Rollennamen übersetzt
class E_Rollennamen(unittest.TestCase):
   def test_katalog_und_api(self):
      """Rollennamen DE/EN aus dem Katalog, GET benutzer und ich in der Sprache der Anfrage.
      role names DE/EN from the catalogue, GET benutzer and ich in the request language."""
      from pyalc7t import konto as K
      self.assertEqual(K.rollen_namen("de"), dict(betrachter="Betrachter", einfach="Einfach", bediener="Bediener",
                                                  verwalter="Verwalter"))
      self.assertEqual(K.rollen_namen("en"), dict(betrachter="Viewer", einfach="Simple", bediener="Operator",
                                                  verwalter="Administrator"))
      k = neues_konto()
      self.assertEqual(k.oeffentlich("anna")["rolle_text"], "Einfach")
      self.assertEqual(k.oeffentlich("anna", "en")["rolle_text"], "Simple")
      srv = server(k)
      self.addCleanup(srv.stoppen)
      chef = anmelden(srv, "chef")
      c, d = hole(srv, "/api/v1/benutzer?lang=en", schl=chef)
      self.assertEqual(c, 200, d)
      self.assertEqual(d["rollen"]["verwalter"], "Administrator")
      self.assertEqual({b["name"]: b["rolle_text"] for b in d["benutzer"]}["bert"], "Operator")
      self.assertEqual(hole(srv, "/api/v1/benutzer", schl=chef)[1]["rollen"]["bediener"], "Bediener")
      self.assertEqual(hole(srv, "/api/v1/ich?lang=en", schl=chef)[1]["rolle_text"], "Administrator")
      self.assertIn("rollen_namen(T.sprache())", _lesen(SRC, "schnittstellendialog.py"))


# =========================================================================== 17 + 23: Gestaltung, Lexikon
class F_GestaltungLexikon(unittest.TestCase):
   def test_gruppentitel_ueber_dem_kasten(self):
      """Gruppentitel im Mac-Stil: über dem Kasten, kein Hintergrund-Verlauf auf der Rahmenlinie mehr.
      group title in Mac style: above the box, no background gradient on the frame line any more."""
      from pyalc7t import gestaltung as G
      css = G.css()
      self.assertIn(".karte>h2:first-child{display:block;max-width:100%;margin:-46px 0 22px -12px;", css)
      self.assertNotIn("linear-gradient(var(--hg) 0 50%", css)
      self.assertIn("margin:40px 0", css)

   def test_lexikon_download_zeile(self):
      """Ladelexikon: Download-Zeile auf der Titelseite (PDF-Vorlage und Hilfeseiten DE/EN).
      charging lexicon: download line on the title page (PDF source and help pages DE/EN)."""
      sys.path.insert(0, os.path.join(WURZEL, "werkzeuge"))
      import lexikon_erzeugen as LX
      d = LX.laden()
      for sp, wort in (("de", "Herunterladen:"), ("en", "Download:")):
         h = LX.html_seite(d, sp, "0.9.3", "2026-12-27", ziel="pdf")
         titel = h[h.index('<div class="titelseite">'):h.index("</div>", h.index('<div class="titelseite">'))]
         self.assertIn('class="download"', titel)
         self.assertIn(wort, titel)
         self.assertIn("https://github.com/8818freak/Akku-Werkzeug/releases", titel)
         self.assertIn('class="download"', _lesen(SRC, "Manual", "lexikon", "lexikon.%s.html" % sp))


if __name__ == "__main__":
   unittest.main()
