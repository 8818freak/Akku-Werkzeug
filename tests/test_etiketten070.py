# -*- coding: utf-8 -*-
# Mac-App 0.7.0: ein Etikettendialog, „Vorhandene Etiketten“, „immer diese“, freie Hälfte bei ungerader Anzahl
# (11353) mit Warteschlange, „Beginnen bei“ nur A4, Gast-/Erstaufnahme-Oberfläche, Ladelotse-Webseite.
# Nur mit lp-Attrappe – nie echt drucken; eigenes HOME; offscreen.
# 0.7.0: one label dialog, labels on hand, odd count on two-up rolls, guest/first check-in UI, pilot web page.
import json, os, re, sys, unittest, urllib.request, urllib.error

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-1234567890"


class LpAttrappe(object):
   """Ersetzt drucken.ausfuehren; zählt Seiten der gesendeten PDFs. / replaces drucken.ausfuehren."""

   def __init__(self, fehler=False):
      self.befehle, self.seiten, self.fehler = [], [], fehler

   def __call__(self, befehl):
      self.befehle.append(list(befehl))
      if befehl[:2] == ["lpstat", "-e"]:
         return 0, "DYMO_LabelWriter_320\n"
      if befehl[:2] == ["lpstat", "-d"]:
         return 0, "system default destination: DYMO_LabelWriter_320\n"
      if befehl[0] == "lpoptions":
         return 0, "PageSize/Media Size: *w72h72 w54h144 w72h154 w79h252.2\n"
      if befehl[0] == "lp":
         if self.fehler:
            return 1, "lp: Fehler"
         with open(befehl[-1], "rb") as f:
            roh = f.read()
         self.seiten.append(len(re.findall(rb"/Type /Page\b", roh)))
         return 0, "request id is DYMO_LabelWriter_320-9 (1 file(s))\n"
      return 1, "unbekannt"


def akku_anlegen(nr, bauform="AA", cnenn=2.0):
   from pyalc7t import akkudb
   name = "T070-%s" % bauform
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform) VALUES(?,?,?,?,?,?,?)",
                (name, AKKU_TYP_NIMH, 1, cnenn, cnenn * 0.5, cnenn * 0.2, bauform))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))


class Basis(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      for nr in ("12", "13", "14"):
         akku_anlegen(nr, "AA")
      akku_anlegen("15", "AAA")

   def setUp(self):
      from pyalc7t import drucken, etiketten_wahl as EW
      self.EW = EW
      self.attrappe = LpAttrappe()
      self._alt = drucken.ausfuehren
      drucken.ausfuehren = self.attrappe
      EW.vorhandene_setzen([]); EW.immer_setzen(""); EW.ungerade_setzen("doppelt"); EW.nach_anlegen_setzen("fragen")
      EW.leeren()

   def tearDown(self):
      from pyalc7t import drucken
      drucken.ausfuehren = self._alt
      self.EW.vorhandene_setzen([]); self.EW.immer_setzen(""); self.EW.leeren()


class Wahl(Basis):
   def test_nur_11353_nie_11355(self):
      from pyalc7t import drucken
      self.EW.vorhandene_setzen(["dymo11353"])
      self.assertEqual(self.EW.passend("AA", "dymo11355", "wickel")[0], "dymo11353")
      self.assertEqual(self.EW.passend("D", "dymo11352", "wickel")[0], "dymo11353")
      cfg = drucken.vorlage_fuer("12", {"name": "DYMO_LabelWriter_320", "dymo": True})
      self.assertEqual(cfg["medium"], "dymo11353")
      # ohne Einschränkung: 0.9.2 das eingelegte Etikett laut Warteschlange (Attrappe: *w72h72 = 11353), ohne
      # Voreinstellung die Dymo-Zuordnung / without restriction: 0.9.2 the loaded label per queue, else the mapping
      self.EW.vorhandene_setzen([])
      self.assertEqual(drucken.vorlage_fuer("12", {"name": "DYMO_LabelWriter_320", "dymo": True})["medium"], "dymo11353")
      drucken.ausfuehren = lambda b: (1, "") if b[0] == "lpoptions" else self.attrappe(b)
      self.assertEqual(drucken.vorlage_fuer("12", {"name": "DYMO_LabelWriter_320", "dymo": True})["medium"], "dymo11355")
      drucken.ausfuehren = self.attrappe

   def test_immer_diese(self):
      self.EW.vorhandene_setzen(["dymo11353", "bogen:3666"])
      self.EW.immer_setzen("bogen:3666")
      self.assertEqual(self.EW.passend("AAA", "dymo11353", "wickel")[0], "bogen:3666")
      self.EW.vorhandene_setzen(["dymo11353"])          # nicht mehr vorhanden → ungültig / no longer on hand
      self.assertEqual(self.EW.immer_diese(), "")

   def test_aufteilen_doppelt_leer(self):
      cfg = dict(medium="dymo11353", bauform="AAA", art="wickel")
      t = self.EW.aufteilen(["1", "2", "3"], cfg, "doppelt")
      self.assertEqual(t["drucken"], ["1", "2", "3", "3"]); self.assertEqual(t["aufgefuellt"], 1)
      t = self.EW.aufteilen(["1", "2", "3"], cfg, "leer")
      self.assertEqual(t["drucken"], ["1", "2", "3"])
      # Bögen und Einzeletiketten: nichts aufteilen / sheets and single labels: no split
      self.assertEqual(self.EW.aufteilen(["1"], dict(medium="bogen:3666"), "doppelt")["drucken"], ["1"])
      self.assertEqual(self.EW.aufteilen(["1"], dict(medium="dymo11355"), "sammeln")["gesammelt"], [])

   def test_sammeln_und_jetzt_drucken(self):
      from pyalc7t import drucken
      cfg = dict(medium="dymo11353", bauform="AAA", art="wickel")
      t = self.EW.aufteilen(["1", "2", "3"], cfg, "sammeln")
      self.assertEqual((t["drucken"], t["gesammelt"]), (["1", "2"], ["3"]))
      self.assertEqual(self.EW.anzahl(), 1)
      t = self.EW.aufteilen(["4"], cfg, "sammeln")
      self.assertEqual((t["drucken"], t["gesammelt"]), (["3", "4"], []))
      self.assertEqual(self.EW.anzahl(), 0)
      self.EW.aufteilen(["5"], cfg, "sammeln")
      erg = drucken.warteschlange_drucken("DYMO_LabelWriter_320")
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.attrappe.seiten, [1])                  # 5 + zweites Etikett auf einer Seite
      self.assertEqual(self.EW.anzahl(), 0)
      # Druckfehler → zurück in die Warteschlange / print error → back into the queue
      self.EW.aufteilen(["6"], cfg, "sammeln")
      drucken.ausfuehren = LpAttrappe(fehler=True)
      self.assertFalse(drucken.warteschlange_drucken("DYMO_LabelWriter_320")["ok"])
      self.assertEqual([e["nummer"] for e in self.EW.warteschlange()], ["6"])

   def test_api_drucken_mit_regel_und_start_nur_bogen(self):
      from pyalc7t import drucken
      self.EW.vorhandene_setzen(["dymo11353"])
      erg = drucken.etikett_drucken(["12", "13", "14"], "DYMO_LabelWriter_320", ungerade="sammeln")
      self.assertTrue(erg["ok"], erg)
      self.assertEqual((erg["gesammelt"], erg["warteschlange"]), (1, 1))
      self.assertEqual(self.attrappe.seiten, [1])
      self.EW.leeren(); self.attrappe.seiten.clear()
      # start=1 wird auf Rollen ignoriert: ein Akku + Doppel = eine Seite / start ignored on rolls
      erg = drucken.etikett_drucken(["12"], "DYMO_LabelWriter_320", start=1)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.attrappe.seiten, [1])
      self.assertIn("2 Etikett", erg["meldung"])


class Dialog(Basis):
   def test_ein_dialog_nur_vorhandene(self):
      from pyalc7t import etiketten_bauform_dialog as D, etiketten
      self.EW.vorhandene_setzen(["dymo11353", "bogen:3666"])
      d = D.BauformDialog(None, ["12", "13", "14"])
      self.assertEqual(d.windowTitle(), "Akku-Etiketten")
      medien = [d.medium.itemData(i) for i in range(d.medium.count())]
      self.assertEqual(sorted(medien), ["bogen:3666", "dymo11353"])
      d.drucker.setCurrentIndex(d.drucker.findData("dymo320"))          # Dymo-Vorgabe AA → 11355 – nicht vorhanden
      self.assertEqual(d.medium.currentData(), "dymo11353")
      self.assertFalse(d.start.isEnabled())
      self.assertFalse(d.ungerade_zeile.isHidden())
      d.medium.setCurrentIndex(d.medium.findData("bogen:3666"))
      self.assertTrue(d.start.isEnabled())
      self.assertTrue(d.ungerade_zeile.isHidden())
      # Menü/Akkufenster öffnen denselben Dialog / menu and battery window open the same dialog
      import inspect
      self.assertIn("etiketten_bauform_dialog", inspect.getsource(etiketten.etiketten_drucken))

   def test_dialog_druckt_mit_regel(self):
      from pyalc7t import etiketten_bauform_dialog as D
      self.EW.vorhandene_setzen(["dymo11353"])
      d = D.BauformDialog(None, ["12", "13", "14"])
      d.ungerade.setCurrentIndex(d.ungerade.findData("doppelt"))
      t = d.aufteilen(d._liste())
      self.assertEqual(t["drucken"], ["12", "13", "14", "14"])
      erg = d.lp_drucken(t["drucken"], "DYMO_LabelWriter_320", kopien=1)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.attrappe.seiten, [2])
      d.ungerade.setCurrentIndex(d.ungerade.findData("sammeln"))
      self.assertEqual(self.EW.ungerade_regel(), "sammeln")
      t = d.aufteilen(d._liste())
      self.assertEqual(t["gesammelt"], ["14"])
      d._medium_gewechselt()
      self.assertFalse(d.ws_zeile.isHidden())
      erg = d.warteschlange_drucken("DYMO_LabelWriter_320")
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.EW.anzahl(), 0)

   def test_vorhandene_dialog(self):
      from pyalc7t import etiketten_bauform_dialog as D
      from PySide6 import QtCore
      v = D.VorhandeneDialog(None)
      for i in range(v.liste.count()):
         if v.liste.item(i).data(QtCore.Qt.UserRole) == "dymo11353":
            v.liste.item(i).setCheckState(QtCore.Qt.Checked)
      v.immer.setCurrentIndex(v.immer.findData("dymo11353"))
      v.nach.setCurrentIndex(v.nach.findData("nie"))
      v.speichern()
      self.assertEqual(self.EW.vorhandene(), ["dymo11353"])
      self.assertEqual(self.EW.immer_diese(), "dymo11353")
      self.assertFalse(D.nach_anlegen(None, "12"))                       # „nie“ → kein Dialog / never → no dialog


class GastUndErstaufnahme(Basis):
   def test_gast_oberflaeche(self):
      from pyalc7t import gast_dialog as GD, gast as G
      d = GD.GastAnlegen(None)
      d.von_hand.setChecked(True)
      d.typ.setCurrentIndex(d.typ.findData(AKKU_TYP_NIMH)); d.zellen.setValue(4); d.cnenn.setValue(2.5)
      d.besitzer.setText("Nachbar")
      d.anlegen()
      self.assertTrue(G.ist_gastnummer(d.nummer), d.nummer)
      liste = GD.GastDialog(None)
      self.assertGreaterEqual(liste.tab.rowCount(), 1)
      G.entfernen(d.nummer)
      p = GD.PapierkorbDialog(None)
      self.assertGreaterEqual(p.liste.count(), 1)
      p.liste.setCurrentRow(0)
      from PySide6 import QtWidgets
      alt = QtWidgets.QMessageBox.information
      QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: None)
      try:
         p.wiederherstellen()
      finally:
         QtWidgets.QMessageBox.information = alt
      self.assertTrue(G.ist_gast(d.nummer))
      # Nachfrage: fällige Gäste ergeben einen nicht modalen Dialog / due guests give a non-modal dialog
      n = GD.NachfrageDialog(None, [dict(nummer=d.nummer, besitzer="Nachbar", vname="x", zuletzt="2026-01-01",
                                         gast_seit="2026-01-01")])
      self.assertEqual(n.liste.count(), 1)
      n.behalten()
      # Bericht für den Besitzer: Haken automatisch / owner report: tick set automatically
      from pyalc7t import bericht
      b1, b2 = bericht.BerichtDialog(None, [d.nummer]), bericht.BerichtDialog(None, ["12"])
      self.assertTrue(b1.gast.isChecked())
      self.assertFalse(b2.gast.isChecked())

   def test_erstaufnahme(self):
      from pyalc7t import erstaufnahme_dialog as ED, lotse as L
      d = ED.ErstaufnahmeDialog(None, "13")
      self.assertFalse(d.speichern_k.isEnabled())
      d.ah.setValue(1.2)                                                 # 60 % von 2 Ah → auffällig
      self.assertIn("auffällig", d.urteil.text())
      self.EW.nach_anlegen_setzen("nie")
      d.speichern()
      e = L.erstaufnahme_von("13")
      self.assertTrue(e["auffaellig"])
      h = L.erstaufnahme_html("13")
      self.assertIn("reklamieren", h); self.assertIn("AUFFÄLLIG", h)
      self.assertEqual(L.erstaufnahme_html("14"), "")


class Webseite(Basis):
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

   def hole(self, pfad, daten=None):
      r = urllib.request.Request(self.basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                 method="POST" if daten is not None else "GET")
      r.add_header("Authorization", "Bearer " + TOKEN)
      r.add_header("Content-Type", "application/json")
      try:
         with urllib.request.urlopen(r, timeout=5) as a:
            return a.status, a.read()
      except urllib.error.HTTPError as e:
         return e.code, e.read()

   def test_lotse_seite_und_warteschlange(self):
      c, html = self.hole("/lotse")
      self.assertEqual(c, 200)
      for t in (b"Voll machen", b"Leer und voll", b"Leg los", b"bestaetigt: true", b"confirm(", b"min-height",
                b"Etikett-Warteschlange", b"Gastakkus"):
         self.assertIn(t, html)
      self.assertNotIn(TOKEN.encode(), html)
      c, d = self.hole("/api/v1/etikett/warteschlange")
      self.assertEqual((c, json.loads(d)["anzahl"]), (200, 0))
      self.EW.aufteilen(["12"], dict(medium="dymo11353", bauform="AA", art="wickel"), "sammeln")
      self.assertEqual(json.loads(self.hole("/api/v1/etikett/warteschlange")[1])["anzahl"], 1)
      c, d = self.hole("/api/v1/etikett/warteschlange/drucken", {"drucker": "DYMO_LabelWriter_320"})
      self.assertEqual(c, 200, d)
      self.assertEqual(self.EW.anzahl(), 0)
      c, d = self.hole("/api/v1/etikett", {"akkus": ["12", "13", "14"], "drucker": "DYMO_LabelWriter_320",
                                           "vorlage": "dymo11353", "ungerade": "sammeln"})
      self.assertEqual(c, 200, d)
      self.assertEqual(json.loads(d)["gesammelt"], 1)
      self.assertEqual(self.hole("/api/v1/etikett/warteschlange/leeren", {})[0], 200)
      self.assertEqual(self.EW.anzahl(), 0)
      c, d = self.hole("/api/v1/gast/typen")
      self.assertEqual(c, 200)
      self.assertIn(str(AKKU_TYP_NIMH), json.loads(d)["akkutypen"])

   def test_drucken_aus_gesperrt(self):
      self.srv.httpd.cfg["drucken"] = False
      self.assertEqual(self.hole("/api/v1/etikett/warteschlange")[0], 403)


if __name__ == "__main__":
   unittest.main()
