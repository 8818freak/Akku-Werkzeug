# -*- coding: utf-8 -*-
"""
test_etikettenhinweise094.py – Mac-App 0.9.4 Schritt 7: zentrale Hinweisliste „Etiketten“. Rückfrage entsteht beim
Druck über die API und bleibt offen, Antwort über die Webseiten-Schnittstelle läßt den wartenden Druck weiterlaufen
bzw. verwirft ihn, erneutes Senden schließt die Rückfrage, Druck ohne Bediener → Info-Hinweis + Mitteilung,
Druckfehler / Drucker nicht erreichbar → Fehler-Hinweis, CUPS-Hänger und gestoppter Drucker (Attrappe), Persistenz
über Neustart, Rechte (Token, Rolle „Einfach“, ohne Recht „drucken“), Webseite (Banner, Seite /etiketten), Desktop
(Statuszeile, Dialog). Nur lp-Attrappe – nie echt drucken; eigenes HOME; offscreen.
test_etikettenhinweise094.py – 0.9.4 step 7: central label note list. lp dummy only – never print for real.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import importlib
import json
import os
import sys
import time
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_etiketten094 as E94               # noqa: E402

TOKEN = "testtoken-094-hinweise"
KLEIN, GROSS = E94.KLEIN, E94.GROSS


class CupsDrucker(E94.ZweiDrucker):
   """ZweiDrucker plus lpstat -o / -p: Auftrag hängt bzw. Drucker gestoppt; lp scheitert auf Wunsch.
   ZweiDrucker plus lpstat -o / -p: job stuck or printer stopped; lp fails on request."""

   def __init__(self, *a, **k):
      super().__init__(*a, **k)
      self.haengt, self.gestoppt, self.lp_fehler = False, False, False

   def __call__(self, befehl):
      if befehl[:2] == ["lpstat", "-o"]:
         self.befehle.append(list(befehl))
         return 0, ("%s-1 mathias 1024 Do 31 Dez 10:00:00 2026\n" % befehl[2]) if self.haengt else ""
      if befehl[:2] == ["lpstat", "-p"]:
         self.befehle.append(list(befehl))
         if self.gestoppt:
            return 0, "printer %s disabled since Do 31 Dez 10:00:00 2026 -\n\tMedia jam\n" % befehl[2]
         return 0, "printer %s is idle.  enabled since Do 31 Dez 2026\n" % befehl[2]
      if befehl[0] == "lp" and self.lp_fehler:
         self.befehle.append(list(befehl))
         return 1, "lp: Error - printer not accepting jobs"
      return super().__call__(befehl)


class Basis(E94.Basis):
   def setUp(self):
      super().setUp()
      from pyalc7t import drucken, etiketten_hinweise as EH, meldungen
      self.EH = EH
      self.lp = CupsDrucker()
      drucken.ausfuehren = self.lp
      self._frist = drucken.CUPS_FRIST_S
      drucken.CUPS_FRIST_S = None                 # Beobachtung nur in den CUPS-Tests / observation only there
      self.gemeldet = []
      self._melden = meldungen.melden
      meldungen.melden = lambda art, text, **k: self.gemeldet.append((art, text, k))
      EH.leeren_fuer_test()

   def tearDown(self):
      from pyalc7t import meldungen
      meldungen.melden = self._melden
      self.DR.CUPS_FRIST_S = self._frist
      super().tearDown()

   def rueckfrage_einrichten(self):
      """AA (Akku 32) soll auf 11355, KLEIN hat 11353 → Rückfrage. / AA wants 11355, KLEIN has 11353 → question."""
      self.einstellen(modus="bauform")


class Kern(Basis):
   def test_rueckfrage_bleibt_offen_und_antwort_druckt(self):
      self.rueckfrage_einrichten()
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)
      self.assertEqual(erg["code"], "rolle_wechseln")
      hid = erg["hinweis_id"]
      self.assertEqual(self.lp.gedruckt, [])
      # bleibt offen, auch beim erneuten Fragen keine zweite / stays open, no second one when asked again
      self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)
      o = self.EH.offen()
      self.assertEqual([h["id"] for h in o], [hid])
      self.assertEqual(o[0]["art"], "rueckfrage")
      self.assertEqual(o[0]["auftrag"]["nummern"], ["32"])
      self.assertTrue(any(a == "warnung" for a, _t, _k in self.gemeldet))
      # Antwort „gewechselt“ → wartender Druck läuft, Rolle gemerkt / answer → waiting print runs, roll remembered
      e = self.EH.beantworten(hid, "gewechselt", wer="anna", quelle="schnittstelle")
      self.assertTrue(e["ok"], e)
      self.assertEqual(self.lp.gedruckt[-1][0], KLEIN)
      self.assertEqual(self.ES.eingelegt(KLEIN), ["dymo11355"])
      h = self.EH.hole(hid)
      self.assertEqual((h["zustand"], h["antwort"], h["erledigt_von"]), ("erledigt", "gewechselt", "anna"))
      self.assertEqual(self.EH.zaehlen()["offen"], 0)
      # schon erledigt → keine zweite Ausführung / already done → no second run
      n = len(self.lp.gedruckt)
      self.assertEqual(self.EH.beantworten(hid, "ignorieren")["code"], "erledigt")
      self.assertEqual(len(self.lp.gedruckt), n)

   def test_abbrechen_verwirft(self):
      self.rueckfrage_einrichten()
      hid = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)["hinweis_id"]
      e = self.EH.beantworten(hid, "abbrechen")
      self.assertTrue(e["ok"])
      self.assertEqual(self.lp.gedruckt, [])
      self.assertEqual(self.EH.hole(hid)["antwort"], "abbrechen")

   def test_neu_senden_schliesst_rueckfrage(self):
      """Webseite/alte Clients beantworten selbst und senden mit „wechsel“ neu. / client resends with decisions."""
      self.rueckfrage_einrichten()
      hid = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)["hinweis_id"]
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True, wechsel={"%s|dymo11355" % KLEIN: "ignorieren"})
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.EH.hole(hid)["zustand"], "erledigt")
      self.assertEqual(len(self.lp.gedruckt), 1)

   def test_ohne_bediener_info_und_mitteilung(self):
      self.rueckfrage_einrichten()
      erg = self.DR.etikett_drucken(["32"], KLEIN)
      self.assertTrue(erg["ok"], erg)
      ids = erg["hinweis_ids"]
      infos = [self.EH.hole(i) for i in ids]
      self.assertIn("e094.hinweis_ignoriert", [h["schluessel"] for h in infos])
      self.assertTrue(all(h["zustand"] == "offen" for h in infos))
      self.assertIn("32", infos[0]["akkus"])
      self.assertTrue(any("32" in t for _a, t, _k in self.gemeldet))
      self.assertEqual(len(self.ES.hinweise()), 1)
      self.ES.hinweise_leeren()
      self.assertEqual(self.ES.hinweise(), [])

   def test_anordnung_hinweis_zusammengefasst(self):
      """Hinweise der Anordnung landen in der Liste, gleiche werden zusammengefaßt. / layout notes, merged."""
      from pyalc7t import etiketten_bauform as EB
      alt = EB.anordnen
      EB.anordnen = lambda n, cfg, daten=None: dict(alt(n, cfg, daten), hinweise=["Reicht nicht ganz herum"])
      try:
         self.DR.etikett_drucken(["31"], GROSS)
         self.DR.etikett_drucken(["31"], GROSS)
      finally:
         EB.anordnen = alt
      a = [h for h in self.EH.offen() if "herum" in h["texte"]["de"]]
      self.assertEqual(len(a), 1)
      self.assertEqual(a[0]["anzahl"], 2)

   def test_druckfehler_und_nicht_erreichbar(self):
      self.lp.lp_fehler = True
      erg = self.DR.etikett_drucken(["31"], GROSS)
      self.assertFalse(erg["ok"])
      h = [self.EH.hole(i) for i in erg["hinweis_ids"] if self.EH.hole(i)["art"] == "fehler"][0]
      self.assertEqual(h["zustand"], "offen")
      self.assertIn("not accepting", h["texte"]["de"])
      erg = self.DR.etikett_drucken(["31"], "Gibtsnicht")
      h = self.EH.hole(erg["hinweis_ids"][0])
      self.assertEqual(h["art"], "fehler")
      self.assertIn("Gibtsnicht", h["texte"]["de"])
      self.assertEqual(self.EH.zaehlen()["fehler"], 2)
      self.assertGreaterEqual(self.EH.quittieren(alle_=True), 2)
      self.assertEqual(self.EH.zaehlen()["offen"], 0)

   def test_persistenz_ueber_neustart(self):
      self.rueckfrage_einrichten()
      hid = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)["hinweis_id"]
      from pyalc7t import plattform
      self.assertTrue(os.path.isfile(os.path.join(plattform.daten_ordner(), self.EH.DATEI)))
      EH2 = importlib.reload(self.EH)            # „Neustart“: Modul frisch, Zwischenspeicher leer / fresh module
      h = EH2.hole(hid)
      self.assertEqual((h["zustand"], h["auftrag"]["nummern"]), ("offen", ["32"]))
      self.assertTrue(EH2.beantworten(hid, "ignorieren")["ok"])
      self.assertEqual(len(self.lp.gedruckt), 1)


class Cups(Basis):
   def test_haengt(self):
      self.lp.haengt = True
      h = self.DR.cups_pruefen(GROSS, "%s-1" % GROSS, ["31"], "schnittstelle", "", self.lp)
      self.assertEqual(h["art"], "fehler")
      self.assertIn("Papierstau", h["texte"]["de"])
      self.assertIn("paper jam", h["texte"]["en"])

   def test_gestoppt(self):
      self.lp.gestoppt = True
      h = self.DR.cups_pruefen(GROSS, "%s-1" % GROSS, ["31"], fn=self.lp)
      self.assertIn("Media jam", h["texte"]["de"])

   def test_alles_gut(self):
      self.assertIsNone(self.DR.cups_pruefen(GROSS, "%s-1" % GROSS, ["31"], fn=self.lp))

   def test_auftragsnummer_deutsches_lp(self):
      """Deutsches lp schreibt die Auftragsnummer mit Halbgeviertstrich (am echten Gerät gesehen), lpstat -o mit
      „-“: beide Formen müssen zur selben Nummer führen. / German lp prints an en dash; both forms give the same id."""
      import threading
      gesehen = []
      alt_timer = threading.Timer
      class T(object):
         def __init__(s, frist, fn, args):
            gesehen.append(args[1]); s.daemon = False
         def start(s):
            pass
      threading.Timer = T
      try:
         self.DR.CUPS_FRIST_S = 1
         self.DR._lp_gesendet(GROSS, "Anfrage-ID ist %s\u2013298 (1 Datei(en))" % GROSS)
         self.DR._lp_gesendet(GROSS, "request id is %s-299 (1 file(s))" % GROSS)
      finally:
         threading.Timer = alt_timer
      self.assertEqual(gesehen, ["%s-298" % GROSS, "%s-299" % GROSS])

   def test_beobachtung_nach_dem_druck(self):
      """Nach lp prüft ein Zeitgeber den CUPS-Status (hier nach 0,05 s, nur Attrappe). / timer after lp."""
      self.DR.CUPS_FRIST_S = 0.05
      self.lp.haengt = True
      self.assertTrue(self.DR.etikett_drucken(["31"], GROSS)["ok"])
      for _ in range(100):
         if any(h["quelle"] == "cups" for h in self.EH.offen()):
            break
         time.sleep(0.02)
      f = [h for h in self.EH.offen() if h["quelle"] == "cups"]
      self.assertEqual(len(f), 1)
      self.assertIn(["lpstat", "-o", GROSS], self.lp.befehle)


class Schnittstelle(Basis):
   def setUp(self):
      super().setUp()
      from pyalc7t import zustand as Z, httpdienst as H
      self.z = Z.Zustand(); self.z.setzen([], {})
      self.srv = H.Server(self.z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=True))
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()

   def tearDown(self):
      self.srv.stoppen()
      super().tearDown()

   def hole(self, pfad, daten=None, roh=False):
      r = urllib.request.Request(self.basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                 method="POST" if daten is not None else "GET")
      r.add_header("Authorization", "Bearer " + TOKEN)
      r.add_header("Content-Type", "application/json")
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            b = a.read()
            return a.status, (b.decode("utf-8") if roh else json.loads(b or b"{}"))
      except urllib.error.HTTPError as e:
         return e.code, json.loads(e.read() or b"{}")

   def test_api_ablauf(self):
      self.rueckfrage_einrichten()
      c, d = self.hole("/api/v1/etikett", {"akkus": ["32"], "drucker": KLEIN, "rueckfrage": True})
      self.assertEqual((c, d["code"]), (409, "rolle_wechseln"))      # bestehende Antwort bleibt / unchanged
      hid = d["hinweis_id"]
      c, l = self.hole("/api/v1/etikett/hinweise")
      self.assertEqual((c, l["offen"], l["rueckfragen"]), (200, 1, 1))
      h = l["hinweise"][0]
      self.assertEqual((h["id"], h["art"], h["antworten"]), (hid, "rueckfrage", ["gewechselt", "ignorieren", "abbrechen"]))
      self.assertIn(KLEIN, h["rueckfragen"][0]["text"])
      # englisch / English
      c, l = self.hole("/api/v1/etikett/hinweise?lang=en")
      self.assertIn("waiting", l["hinweise"][0]["text"])
      # falsche Antwort / wrong answer
      c, e = self.hole("/api/v1/etikett/hinweis_antwort", {"id": hid, "antwort": "vielleicht"})
      self.assertEqual(c, 400)
      c, e = self.hole("/api/v1/etikett/hinweis_antwort", {"id": 9999, "antwort": "ok"})
      self.assertEqual(c, 404)
      # Antwort über die Webseite → Druck / answer via the web page → print
      c, e = self.hole("/api/v1/etikett/hinweis_antwort", {"id": hid, "antwort": "ignorieren",
                                                           "frage": h["rueckfragen"][0]["frage"]})
      self.assertEqual(c, 200, e)
      self.assertTrue(e["druck"]["ok"])
      self.assertEqual(self.lp.gedruckt[-1][:2], (KLEIN, "w72h72"))
      self.assertEqual((e["hinweis"]["zustand"], e["rueckfragen"]), ("erledigt", 0))
      c, e = self.hole("/api/v1/etikett/hinweis_antwort", {"id": hid, "antwort": "ignorieren"})
      self.assertEqual(c, 409)
      c, l = self.hole("/api/v1/etikett/hinweise?alle=1")
      self.assertEqual(next(x for x in l["hinweise"] if x["id"] == hid)["zustand"], "erledigt")
      # Fehler-Hinweis bestätigen / acknowledge an error note
      self.lp.lp_fehler = True
      c, d = self.hole("/api/v1/etikett", {"akkus": ["31"], "drucker": GROSS})
      self.assertEqual(c, 400)
      c, b = self.hole("/api/v1/etikett/hinweise_bestaetigen", {"ids": d["hinweis_ids"]})
      self.assertEqual((c, b["fehler"]), (200, 0))
      self.assertGreaterEqual(b["bestaetigt"], 1)
      c, b = self.hole("/api/v1/etikett/hinweise_bestaetigen", {"alle": True})
      self.assertEqual((c, b["offen"]), (200, 0))
      c, i = self.hole("/api/v1/info")
      self.assertTrue(i["etikett_hinweise"])

   def test_drucken_aus_gesperrt(self):
      self.srv.stoppen()
      from pyalc7t import httpdienst as H
      self.srv = H.Server(self.z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False))
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()
      self.assertEqual(self.hole("/api/v1/etikett/hinweise")[0], 403)
      self.assertEqual(self.hole("/api/v1/etikett/hinweis_antwort", {"id": 1, "antwort": "ok"})[0], 403)

   def test_webseite(self):
      c, html = self.hole("/etiketten", roh=True)
      self.assertEqual(c, 200)
      for t in ("etikett/hinweise", "hinweis_antwort", "hinweise_bestaetigen", "e094h.knopf_alle"):
         self.assertIn(t, html)
      c, start = self.hole("/", roh=True)
      for t in ("etiBanner", "e094h.status_offen", "/etiketten"):
         self.assertIn(t, start)
      c, lotse = self.hole("/lotse", roh=True)
      self.assertIn("hinweis_id", lotse)                    # etikettApi schließt die Rückfrage / closes it


class Einfach(Basis):
   """Rolle „Einfach“ darf wie beim Etikettendruck lesen und antworten; ohne Recht „drucken“ 403.
   role "Simple" may read and answer as for label printing; without the right "drucken" 403."""
   def setUp(self):
      super().setUp()
      import test_einfach093 as E93
      self.E93 = E93
      self.k = E93.neues_konto()
      self.k.benutzer_anlegen("dora", "dora-dora-dora", "betrachter")
      self.srv = E93.server(self.k)
      self.anna = E93.anmelden(self.srv, "anna")
      self.dora = E93.anmelden(self.srv, "dora")

   def tearDown(self):
      self.srv.stoppen()
      super().tearDown()

   def test_rechte(self):
      self.rueckfrage_einrichten()
      hid = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)["hinweis_id"]
      c, l = self.E93.hole(self.srv, "/api/v1/etikett/hinweise", schl=self.anna)
      self.assertEqual((c, l["offen"]), (200, 1))
      self.assertEqual(self.E93.hole(self.srv, "/api/v1/etikett/hinweise", schl=self.dora)[0], 403)
      self.assertEqual(self.E93.hole(self.srv, "/api/v1/etikett/hinweis_antwort", {"id": hid, "antwort": "abbrechen"},
                                     schl=self.dora)[0], 403)
      c, e = self.E93.hole(self.srv, "/api/v1/etikett/hinweis_antwort", {"id": hid, "antwort": "abbrechen"},
                           schl=self.anna)
      self.assertEqual(c, 200, e)
      self.assertEqual(self.EH.hole(hid)["erledigt_von"], "anna")
      # Einfach-Benutzer dürfen die Seite /etiketten öffnen (keine Umleitung) / may open the page
      c, html = self.E93.hole(self.srv, "/etiketten", schl=None)
      self.assertIn('location.pathname === "/etiketten"', html)


class Desktop(Basis):
   def test_statuszeile_und_dialog(self):
      from PySide6 import QtWidgets
      from pyalc7t import etiketten_hinweise_dialog as D

      class Alc(object):
         ui = QtWidgets.QMainWindow()
      Alc.ui.statusbar = Alc.ui.statusBar()
      alc = Alc()
      s = D.einrichten(alc, QtWidgets.QMenu())
      self.assertTrue(s.knopf.isHidden())
      self.rueckfrage_einrichten()
      hid = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)["hinweis_id"]
      s.lesen()
      self.assertFalse(s.knopf.isHidden())
      self.assertIn("1", s.knopf.text())
      self.assertIsNotNone(s.dialog)                       # neue Rückfrage von außen → Dialog / dialog opens
      dlg = s.dialog
      self.assertEqual(dlg.tab.rowCount(), 1)
      self.assertTrue(dlg.knoepfe["gewechselt"].isEnabled())
      dlg.antworten("ignorieren")
      for _ in range(200):
         QtWidgets.QApplication.processEvents()
         if self.EH.hole(hid)["zustand"] == "erledigt":
            break
         time.sleep(0.01)
      self.assertEqual(self.EH.hole(hid)["zustand"], "erledigt")
      self.assertEqual(self.EH.hole(hid)["erledigt_quelle"], "desktop")
      self.assertEqual(len(self.lp.gedruckt), 1)
      dlg.close()

   def test_am_desktop_gefragt(self):
      from pyalc7t import etiketten_hinweise_dialog as D
      D.am_desktop_gefragt(dict(drucker=KLEIN, soll="dymo11355", ist="dymo11353", akkus=["32"]), "gewechselt")
      h = self.EH.alle()[-1]
      self.assertEqual((h["art"], h["zustand"], h["quelle"], h["antwort"]), ("rueckfrage", "erledigt", "desktop",
                                                                              "gewechselt"))
      self.assertEqual(self.gemeldet, [])                  # am Desktop beantwortet → keine Mitteilung / none


if __name__ == "__main__":
   unittest.main()
