# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Ladelotse kennzeichnet Schritte, die nur am Ladegerät gehen (Akku einlegen / umstecken / entnehmen):
# Kennzeichen und Katalogtext DE/EN aus der Logik, neue API-Felder, Anzeige in der Planliste des Programms.
# Ohne sichtbare Fenster (Qt offscreen), ohne Geräte, HTTP nur 127.0.0.1 mit freiem Port.
# Mac app 0.9.2: the charging pilot marks steps that are only possible at the charger (insert / move / remove a
# battery): marker and catalogue text DE/EN from the logic, new API fields, display in the program's plan list.
# No visible windows (Qt offscreen), no devices, HTTP on 127.0.0.1 with a free port only.
import json, os, sys, types, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *
from tests.test_lotse087 import akku_anlegen, bild, TOKEN

DE = "Am Ladegerät „ALC 7000 Expert“: Akku 55 in Kanal 1 einlegen"
EN = 'At the charger "ALC 7000 Expert": insert battery 55 in channel 1'


def frei_gemeldet(L, nr="55"):
   """Plan „wartet“ anlegen und den Kanal frei melden lassen. / create a waiting plan and let the channel be free."""
   akku_anlegen(nr)
   L.warten_anlegen(nr, "voll", "g1", 1)
   L.beobachten(bild())
   return [p for p in L.plaene() if p["nummer"] == nr][0]


class Basis(unittest.TestCase):
   def setUp(self):
      from pyalc7t import lotse as L
      self.L = L
      L._NAMEN.clear()
      L.namen_merken(bild()["geraete"])
      for p in L.plaene():
         L.plan_entfernen(p["nummer"])


class A_Logik(Basis):
   def test_einlegen(self):
      L = self.L
      p = frei_gemeldet(L)
      self.assertEqual(p["zustand"], "frei_gemeldet")
      de, en = L.am_geraet(p, "de"), L.am_geraet(p, "en")
      self.assertEqual((de["aktion"], de["schluessel"]), ("einlegen", "lotse_geraet.einlegen"))
      self.assertEqual(de["text"], DE)
      self.assertEqual(en["text"], EN)
      self.assertEqual(de["werte"], {"geraet": "ALC 7000 Expert", "akku": "55", "kanal": "1", "ziel_geraet": "",
                                     "ziel": ""})

   def test_wartet_und_laeuft_ohne_kennzeichen(self):
      L = self.L
      akku_anlegen("56")
      p = L.warten_anlegen("56", "voll", "g1", 1)
      self.assertIsNone(L.am_geraet(p, "de"))
      self.assertFalse(L.plan_api(p)["am_geraet"])
      self.assertIsNone(L.am_geraet(dict(p, zustand="laeuft"), "de"))

   def test_umstecken_und_entnehmen(self):
      L = self.L
      L.namen_merken([dict(id="g2", name="ALC 8500")])
      basis = dict(nummer="57", zweck="pflege", schritte=["pflege:0", "pflege:1"], schritt=1, gid="g1", kanal=1)
      offen = L.am_geraet(dict(basis, zustand="naechster"), "de")
      self.assertEqual((offen["aktion"], offen["schluessel"]), ("umstecken", "lotse_geraet.umstecken_offen"))
      ziel = dict(basis, zustand="naechster", ziel_gid="g2", ziel_kanal=3, ziel_schritt=1)
      self.assertEqual(L.am_geraet(ziel, "de")["text"],
                       "Am Ladegerät „ALC 7000 Expert“: Akku 57 aus Kanal 1 nehmen und in „ALC 8500“ Kanal 3 stecken")
      self.assertEqual(L.am_geraet(ziel, "en")["text"], 'At the charger "ALC 7000 Expert": take battery 57 out of '
                                                         'channel 1 and put it in "ALC 8500" channel 3')
      # veraltetes Ziel (anderer Schritt) zählt nicht / stale target (other step) does not count
      self.assertEqual(L.am_geraet(dict(ziel, ziel_schritt=0), "de")["schluessel"], "lotse_geraet.umstecken_offen")
      # gleicher Kanal → nichts am Gerät / same channel → nothing at the device
      self.assertIsNone(L.am_geraet(dict(ziel, ziel_gid="g1", ziel_kanal=1), "de"))
      # wartet auf Verbindung → kein Handgriff am Akku / waiting for a connection → no battery step
      self.assertIsNone(L.am_geraet(dict(basis, zustand="naechster", wartet_auf="g2"), "de"))
      ent = L.am_geraet(dict(basis, zustand="schritt_fertig"), "en")
      self.assertEqual((ent["aktion"], ent["text"]),
                       ("entnehmen", 'At the charger "ALC 7000 Expert": remove battery 57 from channel 1'))
      self.assertTrue(set(L.AM_GERAET_AKTIONEN) >= {"einlegen", "umstecken", "entnehmen"})

   def test_geraet_anzeige_rueckfall_und_merker(self):
      L = self.L
      self.assertEqual(L._geraet_anzeige("g1"), "ALC 7000 Expert")
      from pyalc7t import geraetemerker
      alt = getattr(geraetemerker, "anzeige", None)
      geraetemerker.anzeige = lambda kennung: "Großer ALC (Arbeitszimmer Regal)" if kennung == "g1" else ""
      try:
         self.assertEqual(L._geraet_anzeige("g1"), "Großer ALC (Arbeitszimmer Regal)")
         p = frei_gemeldet(L, "58")
         self.assertIn("„Großer ALC (Arbeitszimmer Regal)“", L.am_geraet(p, "de")["text"])
         self.assertEqual(L.plan_api(p)["geraet_anzeige"], "Großer ALC (Arbeitszimmer Regal)")
      finally:
         if alt is None:
            del geraetemerker.anzeige
         else:
            geraetemerker.anzeige = alt

   def test_plan_api_felder(self):
      L = self.L
      q = L.plan_api(frei_gemeldet(L))
      self.assertTrue(q["am_geraet"])
      self.assertEqual(q["am_geraet_aktion"], "einlegen")
      self.assertEqual(q["am_geraet_schluessel"], "lotse_geraet.einlegen")
      self.assertEqual((q["am_geraet_text"], q["am_geraet_text_en"]), (DE, EN))
      self.assertEqual(q["am_geraet_werte"]["kanal"], "1")
      self.assertEqual(q["geraet_anzeige"], "ALC 7000 Expert")
      # alte Felder bleiben / old fields stay
      for f in ("status_text", "status_text_en", "kanal_text", "zweck_name"):
         self.assertIn(f, q)


class B_Http(Basis):
   def test_plaene_api(self):
      from pyalc7t import httpdienst as H, zustand as Z
      L = self.L
      frei_gemeldet(L)
      z = Z.Zustand()
      k = Z.kanal_leer(1)
      k.update(statuscode=1, status="bereit")
      z.setzen([dict(id="g1", nr=1, name="ALC 7000 Expert", modell="ALC 7000", treiber="alc7000", kennung="",
                     verbunden=True, schreiben_freigegeben=True, kanaele=[k])], {})
      z.lotse = types.SimpleNamespace(programmiert=True, starten=lambda *a: (True, "gestartet"))
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer " + TOKEN)
         with urllib.request.urlopen(r, timeout=10) as a:
            return json.loads(a.read())
      p = hole("/api/v1/lotse/plaene")["plaene"][0]
      self.assertTrue(p["am_geraet"])
      self.assertEqual((p["am_geraet_text"], p["am_geraet_schluessel"], p["am_geraet_aktion"]),
                       (DE, "lotse_geraet.einlegen", "einlegen"))
      p = hole("/api/v1/lotse/plaene?lang=en")["plaene"][0]
      self.assertEqual(p["am_geraet_text"], EN)
      self.assertEqual(p["am_geraet_werte"]["geraet"], "ALC 7000 Expert")
      # Webseite enthält die Anzeige / web page contains the display
      from pyalc7t import webseiten as W
      self.assertIn("function amGeraet(p)", W.LOTSE)
      self.assertIn("lotse_geraet.hinweis", W.LOTSE)


class C_Dialog(Basis):
   def test_planliste_zeigt_text(self):
      from PySide6 import QtWidgets
      from pyalc7t import lotse_dialog as LD, texte
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      L = self.L
      frei_gemeldet(L)
      akku_anlegen("59")
      L.warten_anlegen("59", "voll", "g1", 1)     # wartet: ohne Kennzeichen / waiting: no marker
      # nur die Planliste des Dialogs, ohne Geräte und ohne Fenster / only the dialog's plan list, no devices
      f = types.SimpleNamespace(alc=None, planliste=QtWidgets.QListWidget(),
                                plan_box=QtWidgets.QGroupBox(), k_plan_weg=QtWidgets.QPushButton())
      alt = texte.sprache
      texte.sprache = lambda: "de"
      try:
         LD.LotseDialog.plaene_laden(f)
      finally:
         texte.sprache = alt
      self.assertEqual(f.planliste.count(), 2)
      zeilen = {f.planliste.item(i).text(): f.planliste.item(i) for i in range(2)}
      mit = [t for t in zeilen if DE in t]
      self.assertEqual(len(mit), 1, list(zeilen))
      self.assertIn(L.AM_GERAET_SYMBOL + " " + DE, mit[0])
      self.assertTrue(zeilen[mit[0]].font().bold())
      ohne = [t for t in zeilen if t not in mit][0]
      self.assertNotIn(L.AM_GERAET_SYMBOL, ohne)
      self.assertFalse(zeilen[ohne].font().bold())
      app.processEvents()


if __name__ == "__main__":
   unittest.main()
