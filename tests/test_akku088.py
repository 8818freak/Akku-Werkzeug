# -*- coding: utf-8 -*-
# Mac-App 0.8.8: Akkutyp und Akku am Handy/auf der Webseite anlegen (API akkus/auswahl, akkus/typ, akkus/neu),
# Rechte (Token nur mit Schalter „akkus“), „Etikett drucken?“-Angaben, Webseite /akku-neu.
# Eigenes HOME, offscreen, nur 127.0.0.1, nie echt drucken.
# 0.8.8: create battery types and batteries via the API; rights; label info; web page. Loopback only, no printing.
import json, os, sys, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-088-abcdef"


class AkkuAnlegen(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass

   def server(self, akkus=True, drucken=False):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=drucken, akkus=akkus), None)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv

   def hole(self, srv, pfad, daten=None, roh=False):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      r.add_header("Authorization", "Bearer " + TOKEN)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            t = a.read()
            return a.status, (t.decode() if roh else json.loads(t))
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_typ_und_akku(self):
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/akkus/auswahl")
      self.assertEqual(c, 200, d)
      self.assertTrue(d["darf_anlegen"])
      self.assertIn(str(AKKU_TYP_NIMH), d["akkutypen"]); self.assertIn("AA (Mignon)", d["bauformen"])
      self.assertFalse(d["etikett"]["moeglich"])               # Drucken aus / printing off
      c, t = self.hole(srv, "/api/v1/akkus/typ", dict(name="Test AA 088", akkutyp=AKKU_TYP_NIMH, zellen=1,
                                                       cnenn="2,1", hersteller="Panasonic", bauform="AA (Mignon)"))
      self.assertEqual(c, 200, t)
      vid = t["typ"]["id"]
      self.assertTrue(t["typ"]["kennung"])
      # doppelter Name abgelehnt / duplicate name refused
      self.assertEqual(self.hole(srv, "/api/v1/akkus/typ", dict(name="Test AA 088", akkutyp=AKKU_TYP_NIMH, zellen=1,
                                                               cnenn=2))[0], 400)
      c, a = self.hole(srv, "/api/v1/akkus/neu", dict(vorlage_id=vid, bezeichnung="vom Handy"))
      self.assertEqual(c, 200, a)
      nr = a["nummer"]
      self.assertEqual(a["vorlage"], "Test AA 088")
      self.assertEqual(a["etikett"]["frage"], "fragen")
      self.assertFalse(a["etikett"]["moeglich"])
      # gleiche Nummer abgelehnt, mit Vorschlag / same number refused, with suggestion
      c, f = self.hole(srv, "/api/v1/akkus/neu", dict(vorlage_id=vid, nummer=nr))
      self.assertEqual(c, 400); self.assertIn("Niedrigste freie", f["meldung"])
      # Gastnummer abgelehnt / guest number refused
      self.assertEqual(self.hole(srv, "/api/v1/akkus/neu", dict(vorlage_id=vid, nummer="G-007"))[0], 400)
      # über Kennung / by text id
      c, a2 = self.hole(srv, "/api/v1/akkus/neu", dict(vorlage_kennung=t["typ"]["kennung"], nummer="X88"))
      self.assertEqual((c, a2["nummer"]), (200, "X88"))
      c, l = self.hole(srv, "/api/v1/akkus?suche=X88")
      self.assertEqual([x["nummer"] for x in l["akkus"]], ["X88"])
      from pyalc7t import akkudb
      self.assertIn("angelegt", akkudb.db().execute("SELECT text FROM logbuch WHERE nummer='X88'").fetchone()[0])

   def test_fehlerhafte_werte(self):
      srv = self.server()
      for d in (dict(name="", akkutyp=AKKU_TYP_NIMH, zellen=1, cnenn=2), dict(name="a", akkutyp=999, zellen=1, cnenn=2),
                dict(name="b", akkutyp=AKKU_TYP_NIMH, zellen=0, cnenn=2), dict(name="c", akkutyp=AKKU_TYP_NIMH,
                                                                              zellen=1, cnenn=2, ilad=9),
                dict(name="Gast: x", akkutyp=AKKU_TYP_NIMH, zellen=1, cnenn=2)):
         self.assertEqual(self.hole(srv, "/api/v1/akkus/typ", d)[0], 400, d)
      self.assertEqual(self.hole(srv, "/api/v1/akkus/neu", dict(vorlage_id=999999))[0], 400)

   def test_token_ohne_schalter(self):
      srv = self.server(akkus=False)
      c, d = self.hole(srv, "/api/v1/akkus/auswahl")
      self.assertEqual(c, 200); self.assertFalse(d["darf_anlegen"])
      c, d = self.hole(srv, "/api/v1/akkus/typ", dict(name="nein", akkutyp=AKKU_TYP_NIMH, zellen=1, cnenn=2))
      self.assertEqual(c, 403); self.assertIn("akkus".capitalize(), d["meldung"])

   def test_etikett_moeglich_mit_drucken(self):
      srv = self.server(drucken=True)
      c, d = self.hole(srv, "/api/v1/akkus/auswahl")
      self.assertTrue(d["etikett"]["moeglich"])
      self.assertIn(d["etikett"]["ungerade"], ("doppelt", "sammeln", "leer"))

   def test_webseite(self):
      srv = self.server()
      c, t = self.hole(srv, "/akku-neu", roh=True)
      self.assertEqual(c, 200)
      self.assertIn("akkus/neu", t); self.assertIn("sammeln", t); self.assertIn("Etikett drucken", t)
      c, i = self.hole(srv, "/api/v1/info")
      self.assertTrue(i["akku_anlegen"])

   def test_naion_familie(self):
      from pyalc7t import empfehlung as EMP
      self.assertEqual(EMP.familie(dict(akkutyp=AKKU_TYP_NAION, chemie="")), "li")


class ZweiKnoepfe(unittest.TestCase):
   """Mac-App 0.8.8: Speichern-Dialog mit „Speichern“ (Standard) und „Speichern und öffnen“, nichts öffnet von selbst.
   0.8.8: save dialog with two buttons, nothing opens by itself."""
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def test_knoepfe_und_tasten(self):
      from PySide6 import QtCore, QtGui, QtWidgets
      from pyalc7t import speichern as SP
      ziel = os.path.join(os.environ["HOME"], "Test 088.pdf")
      dlg, z = SP.dialog(None, "Test", ziel, "PDF (*.pdf)", "pdf")
      self.addCleanup(dlg.deleteLater)
      texte = [b.text() for b in dlg.findChildren(QtWidgets.QPushButton)]
      self.assertIn(SP.KNOPF_SPEICHERN, texte); self.assertIn(SP.KNOPF_OEFFNEN, texte)
      self.assertIn("Return", dlg._knopf_oeffnen.toolTip())
      tasten = {k.key().toString() for k in dlg.findChildren(QtGui.QShortcut)}
      self.assertTrue(any("Enter" in t for t in tasten), tasten)
      self.assertFalse(z["oeffnen"])
      dlg.selectFile(ziel)
      dlg._und_oeffnen()
      self.assertTrue(z["oeffnen"])
      self.assertEqual(dlg.result(), QtWidgets.QDialog.Accepted)

   def test_oeffnen_nur_auf_wunsch(self):
      from pyalc7t import speichern as SP, plattform
      auf = []
      alt = plattform.oeffnen
      plattform.oeffnen = lambda p: auf.append(p)
      try:
         self.assertFalse(SP.oeffnen_falls("/x.pdf", False))
         self.assertTrue(SP.oeffnen_falls("/x.pdf", True))
      finally:
         plattform.oeffnen = alt
      self.assertEqual(auf, ["/x.pdf"])

   def test_kein_automatisches_oeffnen_mehr(self):
      # an den Stellen, die Dateien erzeugen, gibt es kein bedingungsloses plattform.oeffnen(pfad) mehr
      # no unconditional plattform.oeffnen(pfad) left where files are created
      src = os.path.join(os.path.dirname(HIER), "src", "pyalc7t")
      for n in ("bericht.py", "etiketten.py", "etiketten_bauform_dialog.py", "pruefassistent.py"):
         t = open(os.path.join(src, n), encoding="utf-8").read()
         self.assertNotIn("plattform.oeffnen(pfad)", t, n)
         self.assertIn("speichern_unter", t, n)


if __name__ == "__main__":
   unittest.main()
