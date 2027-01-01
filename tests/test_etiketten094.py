# -*- coding: utf-8 -*-
"""
test_etiketten094.py – Mac-App 0.9.4: Etiketten-Block. Druckerwahl je Etikettenart, Aufteilung gemischter Aufträge
auf mehrere (gleiche) Drucker, Wechselfrage „Bitte Rolle X in Drucker Y einlegen“ (Gewechselt / Ignorieren /
Abbrechen) ohne Qt, Druck ohne Bediener (eingelegte Rolle + Hinweis), Migration der alten Einstellungen, Tabelle je
Bauform, Dymo 11353 mit Code + Nummer, „Nummer immer in Klarschrift“, Vorschau-Markierung (grau), Schnittstelle.
Nur lp-Attrappe – nie echt drucken; eigenes HOME; offscreen.
test_etiketten094.py – 0.9.4: label block. Printer choice per label type, splitting mixed jobs over several
(identical) printers, roll change question without Qt, unattended printing (loaded roll + note), migration of the old
settings, table per cell size, Dymo 11353 with code + number, "number always in plain text", preview marking (grey),
interface. lp dummy only – never print for real; own HOME; offscreen.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import json
import os
import re
import sys
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_etiketten070 import akku_anlegen      # noqa: E402

TOKEN = "testtoken-094-etiketten"
KLEIN, GROSS = "LW320_klein", "LW320_gross"


class ZweiDrucker(object):
   """Attrappe für lpstat/lpoptions/lp mit zwei gleichen LabelWriter 320; Vorgabe der Warteschlange je Drucker.
   dummy for lpstat/lpoptions/lp with two identical LabelWriter 320; queue default per printer."""

   def __init__(self, vorgaben=None, namen=(KLEIN, GROSS)):
      self.namen = list(namen)
      self.vorgaben = dict(vorgaben or {KLEIN: "w72h72", GROSS: "w72h154"})
      self.befehle, self.gedruckt = [], []

   def __call__(self, befehl):
      self.befehle.append(list(befehl))
      if befehl[:2] == ["lpstat", "-e"]:
         return 0, "".join(n + "\n" for n in self.namen)
      if befehl[:2] == ["lpstat", "-d"]:
         return 0, "system default destination: %s\n" % self.namen[0]
      if befehl[0] == "lpoptions":
         v = self.vorgaben.get(befehl[2], "")
         seiten = ["w72h72", "w54h144", "w72h154", "w79h252.2"]
         return 0, "PageSize/Media Size: " + " ".join(("*" + s) if s == v else s for s in seiten) + "\n"
      if befehl[0] == "lp":
         seite = next((x.split("=", 1)[1] for x in befehl if x.startswith("PageSize=")), "")
         with open(befehl[-1], "rb") as f:
            n = len(re.findall(rb"/Type /Page\b", f.read()))
         self.gedruckt.append((befehl[2], seite, n))
         return 0, "request id is %s-1 (1 file(s))\n" % befehl[2]
      return 1, "unbekannt"


class Basis(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      cls.CFG = ALCCONFIG
      akku_anlegen("31", "AAA")
      akku_anlegen("32", "AA")
      akku_anlegen("33", "D")

   def setUp(self):
      from pyalc7t import drucken, etiketten_einstellung as ES, etiketten_wahl as EW
      self.DR, self.ES, self.EW = drucken, ES, EW
      self._alt = drucken.ausfuehren
      self.lp = ZweiDrucker()
      drucken.ausfuehren = self.lp
      for k in ("etiketten_einstellung", "etiketten_hinweise", "etikett_bauform", "etiketten_immer",
                "etikett_lp_drucker"):
         self.CFG.put("pyalc7t", k, "")
      EW.vorhandene_setzen([]); EW.leeren(); EW.ungerade_setzen("doppelt")
      # Mac-App 0.9.4 Schritt 7: zentrale Hinweisliste leeren / clear the central note list
      from pyalc7t import etiketten_hinweise as EH
      EH.leeren_fuer_test()

   def tearDown(self):
      self.DR.ausfuehren = self._alt

   def einstellen(self, **w):
      d = self.ES.laden(); d.update(w)
      return self.ES.speichern(d)


class Migration(Basis):
   def test_werk_wie_bisher(self):
      """Ohne alte und neue Einstellung: eine Art = die eingelegte Rolle, Nummer immer an, nichts aktiv.
      without any setting: one type = the loaded roll, number always on, nothing active."""
      d = self.ES.laden()
      self.assertEqual((d["modus"], d["arten"], d["nummer_immer"]), ("eine", [], True))
      self.assertFalse(self.ES.aktiv(d))
      self.assertIsNone(self.ES.soll("AA", d)[0])
      self.assertFalse(self.ES.gespeichert())

   def test_immer_diese_und_eigene_felder(self):
      """„Immer diese“ → alles auf eine Etikettenart; eigene globale Felder/Code → Vorgabe für alle Bauformen.
      "always this one" → everything on one type; own global fields/code → default for all cell sizes."""
      self.CFG.put("pyalc7t", "etiketten_immer", "dymo11352")
      self.CFG.put("pyalc7t", "etikett_bauform", json.dumps(dict(felder=["kapazitaet", "nummer"], code="qr",
                                                                 inhalt="kurz", drucker="dymo320")))
      d = self.ES.laden()
      self.assertEqual((d["modus"], d["arten"]), ("eine", ["dymo11352"]))
      self.assertEqual(d["alle"], dict(felder=["kapazitaet", "nummer"], code="qr", inhalt="kurz"))
      self.assertEqual(self.EW.immer_diese(), "dymo11352")
      self.assertEqual(self.ES.soll("AAA", d)[0], "dymo11352")
      cfg = self.ES.cfg_fuer("AA", "dymo11353", d)
      self.assertEqual((cfg["felder"], cfg["code"], cfg["inhalt"]), (["kapazitaet", "nummer"], "qr", "kurz"))
      self.assertFalse(self.ES.gespeichert())           # Migration überschreibt nichts / migration writes nothing

   def test_werkfelder_nicht_uebernommen(self):
      """Felder ab Werk (alt) → neue Vorgabe je Etikettengröße (11353: nur Nummer neben dem Code).
      factory fields (old) → new default per label size (11353: number only next to the code)."""
      from pyalc7t import etiketten_bauform as EB
      self.CFG.put("pyalc7t", "etikett_bauform", json.dumps(dict(felder=list(EB.STD_FELDER), code="auto")))
      d = self.ES.laden()
      self.assertEqual(d["alle"], {})
      self.assertEqual(self.ES.cfg_fuer("AAA", "dymo11353", d)["felder"], ["nummer"])
      self.assertEqual(self.ES.cfg_fuer("AA", "dymo11352", d)["felder"], list(EB.STD_FELDER))

   def test_immer_setzen_nach_speichern(self):
      """„Immer diese“ (alte Schnittstelle) wirkt auch auf die gespeicherte neue Einstellung.
      "always this one" (old interface) also acts on the stored new setting."""
      self.einstellen(modus="bauform")
      self.EW.immer_setzen("dymo11353")
      self.assertEqual((self.ES.laden()["modus"], self.ES.laden()["arten"]), ("eine", ["dymo11353"]))
      self.EW.immer_setzen("")
      self.assertEqual(self.ES.laden()["arten"], [])


class Wahl(Basis):
   def test_soll_je_modus(self):
      d = self.einstellen(modus="bauform")
      self.assertEqual(self.ES.soll("AAA", d)[0], "dymo11353")
      self.assertEqual(self.ES.soll("AA", d)[0], "dymo11355")
      self.assertEqual(self.ES.soll("D", d)[0], "dymo11352")
      d = self.einstellen(modus="zwei", arten=["dymo11353", "dymo11352"])
      self.assertEqual([self.ES.soll(b, d)[0] for b in ("AAA", "AA", "D")], ["dymo11353", "dymo11352", "dymo11352"])
      d = self.einstellen(modus="eine", arten=["dymo11355"])
      self.assertEqual({self.ES.soll(b, d)[0] for b in ("AAA", "AA", "D", "Pack")}, {"dymo11355"})

   def test_tabelle_je_bauform(self):
      """Eigene Werte je Bauform; gleich der Vorgabe wird nicht gespeichert. / own values; defaults not stored."""
      d = self.einstellen(modus="bauform")
      self.ES.eintrag_setzen(d, "AA", medium="dymo11352", felder=["name", "nummer"], code="kein")
      self.ES.eintrag_setzen(d, "AAA", medium="dymo11353", felder=["nummer"])     # = Vorgabe / = default
      d = self.ES.speichern(d)
      self.assertEqual(d["bauformen"], {"AA": dict(medium="dymo11352", felder=["name", "nummer"], code="kein")})
      self.assertEqual(self.ES.soll("AA", d)[0], "dymo11352")
      cfg = self.ES.cfg_fuer("AA", "dymo11352", d)
      self.assertEqual((cfg["felder"], cfg["code"]), (["name", "nummer"], "kein"))

   def test_plan_automatisch_zwei_gleiche_drucker(self):
      """Zwei LW 320, je einer pro Etikettenart: Aufträge je Drucker. / two LW 320, one per type: jobs per printer."""
      from pyalc7t import etiketten_verteilen as EV
      d = self.einstellen(modus="zwei", arten=["dymo11353", "dymo11352"])
      p = EV.plan([("31", "dymo11353"), ("32", "dymo11352"), ("33", "dymo11352")], [KLEIN, GROSS], KLEIN, True, d)
      self.assertEqual([(a["drucker"], a["soll"], a["nummern"]) for a in p],
                       [(KLEIN, "dymo11353", ["31"]), (GROSS, "dymo11352", ["32", "33"])])
      # ohne automatisch alles auf den gewählten / without automatic everything to the chosen one
      p = EV.plan([("31", "dymo11353"), ("32", "dymo11352")], [KLEIN, GROSS], KLEIN, False, d)
      self.assertEqual({a["drucker"] for a in p}, {KLEIN})

   def test_aufteilen_echter_druckweg(self):
      """Gemischter Auftrag „auto“ wird je Drucker aufgeteilt (lp je Warteschlange mit passender Seite).
      a mixed "auto" job is split per printer (lp per queue with the matching page)."""
      self.einstellen(modus="zwei", arten=["dymo11353", "dymo11352"])
      erg = self.DR.etikett_drucken(["31", "32", "33"], "auto")
      self.assertTrue(erg["ok"], erg)
      ziele = sorted({(p, s) for p, s, _n in self.lp.gedruckt})
      self.assertEqual(ziele, [(GROSS, "w72h154"), (KLEIN, "w72h72")])
      self.assertEqual({x["drucker"] for x in erg["drucker_auftraege"]}, {KLEIN, GROSS})

   def test_eingestellte_rollen_vor_cups(self):
      """Eingestellte Rolle geht der CUPS-Vorgabe vor; Twin: zwei Rollen + Fach. / set roll before CUPS; twin."""
      d = self.einstellen(modus="bauform")
      self.ES.drucker_setzen(d, KLEIN, ["dymo11355", "dymo11353"], ["Left", "Right"])
      self.ES.speichern(d)
      self.assertEqual(self.ES.eingelegt(KLEIN), ["dymo11355", "dymo11353"])
      self.assertEqual(self.ES.eingelegt(GROSS), ["dymo11352"])           # CUPS-Vorgabe / CUPS default
      self.assertEqual(self.ES.fach(KLEIN, "dymo11353"), "Right")
      erg = self.DR.etikett_drucken(["31"], "auto")
      self.assertTrue(erg["ok"], erg)
      lp = [b for b in self.lp.befehle if b[0] == "lp"][-1]
      self.assertIn("InputSlot=Right", lp)


class Wechsel(Basis):
   def setUp(self):
      super().setUp()
      self.lp.namen = [KLEIN]                 # nur ein Drucker mit 11353 / one printer with 11353
      self.einstellen(modus="bauform")

   def test_frage_ohne_qt(self):
      from pyalc7t import etiketten_verteilen as EV
      a = dict(drucker=KLEIN, soll="dymo11355", nummern=["32"])
      q = EV.frage(a)
      self.assertEqual((q["soll"], q["ist"], q["akkus"]), ("dymo11355", "dymo11353", ["32"]))
      self.assertIn(KLEIN, q["text"])
      self.assertIsNone(EV.frage(dict(a, soll="dymo11353")))            # paßt / matches
      self.lp.vorgaben = {}                                              # Rolle unbekannt / roll unknown
      self.assertIsNone(EV.frage(a))

   def test_rueckfrage_dann_gewechselt(self):
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)
      self.assertEqual(erg["code"], "rolle_wechseln")
      self.assertEqual(self.lp.gedruckt, [])                             # nichts gedruckt / nothing printed
      q = erg["rueckfragen"][0]
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True,
                                    wechsel={"%s|%s" % (q["drucker"], q["soll"]): "gewechselt"})
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.lp.gedruckt[-1][:2], (KLEIN, "w54h144"))
      self.assertEqual(self.ES.eingelegt(KLEIN), ["dymo11355"])         # gemerkt / remembered
      # jetzt paßt die Rolle: keine Frage mehr / now the roll matches: no more question
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True)
      self.assertTrue(erg["ok"], erg)

   def test_ignorieren_und_abbrechen(self):
      w = [dict(drucker=KLEIN, soll="dymo11355", entscheidung="ignorieren")]
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True, wechsel=w)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.lp.gedruckt[-1][:2], (KLEIN, "w72h72"))     # passend auf 11353 / fit to 11353
      self.assertEqual(self.ES.eingelegt(KLEIN), ["dymo11353"])         # nicht gemerkt / not remembered
      n = len(self.lp.gedruckt)
      erg = self.DR.etikett_drucken(["32"], KLEIN, rueckfrage=True, wechsel={"%s|dymo11355" % KLEIN: "abbrechen"})
      self.assertTrue(erg["ok"])
      self.assertEqual((len(self.lp.gedruckt), erg["abgebrochen"]), (n, ["32"]))

   def test_ohne_bediener(self):
      """Automatischer Druck (Dienst/Pi, alte Clients): keine Rückfrage, eingelegte Rolle, Hinweis.
      unattended print: no question, loaded roll, note."""
      erg = self.DR.etikett_drucken(["32"], KLEIN)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.lp.gedruckt[-1][:2], (KLEIN, "w72h72"))
      self.assertEqual(len(erg["hinweise"]), 1)
      h = self.ES.hinweise()
      self.assertEqual(len(h), 1)
      self.assertIn("32", h[0]["de"]); self.assertIn("32", h[0]["en"])

   def test_werk_ohne_frage(self):
      """Werkseinstellung (eingelegte Rolle): wie bis 0.9.3, nie eine Frage. / factory: as before, never a question."""
      self.einstellen(modus="eine", arten=[])
      erg = self.DR.etikett_drucken(["32", "33"], KLEIN, rueckfrage=True)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual({s for _p, s, _n in self.lp.gedruckt}, {"w72h72"})


class Anordnung(Basis):
   DATEN = dict(name="Eneloop Pro", cnenn=0.95, gemessen=0.91, gemessen_am="12/26", typ="NiMH LSD")

   def test_11353_code_und_nummer(self):
      """11353 hochkant: Code oben ~8 mm, Nummer darunter ~4 mm, Geometrie unverändert (Seite w72h72, zwei Plätze).
      11353 portrait: code on top ~8 mm, number below ~4 mm, geometry unchanged."""
      from pyalc7t import etiketten_bauform as EB
      m = EB.MEDIEN["dymo11353"]
      self.assertEqual((m["b"], m["h"], m["seite"], m["plaetze"], m["ppd"]),
                       (9.5, 20.5, (25.4, 25.4), [(1.95, 2.87), (13.9, 2.87)], "w72h72"))
      cfg = self.ES.cfg_fuer("AAA", "dymo11353")
      self.assertEqual(cfg["felder"], ["nummer"])
      lay = EB.anordnen("A-123", cfg, self.DATEN)
      code = [i for i in lay["items"] if i["art"] == "code"]
      text = [i for i in lay["items"] if i["art"] == "text"]
      self.assertEqual(len(code), 1); self.assertEqual([t["text"] for t in text], ["A-123"])
      self.assertGreaterEqual(code[0]["s"], 7.5)
      self.assertLessEqual(text[0]["h"], EB.NUMMER_KLEIN_MM + 0.01)
      self.assertGreater(text[0]["y"], code[0]["y"] + code[0]["s"])
      self.assertLessEqual(text[0]["y"] + text[0]["h"], lay["h"])
      self.assertEqual(lay["weg"], [])

   def test_11353_ohne_warnung_code_breit(self):
      """11353 (AAA/AAAA): kein Hinweis „Code breiter als der halbe Durchmesser“ (Absicht); andere Rollen behalten ihn.
      11353 (AAA/AAAA): no "code wider than half the diameter" note (intended); other rolls keep it."""
      from pyalc7t import etiketten_bauform as EB
      from pyalc7t import texte as T
      breit = T.t("vm093b.code_breit", "de")
      for bf in ("AAA", "AAAA"):
         lay = EB.anordnen("A-123", self.ES.cfg_fuer(bf, "dymo11353"), self.DATEN)
         self.assertTrue(lay["code"] and lay["code"].get("gewoelbt"), bf)   # Code ist breit – nur still / quiet only
         self.assertNotIn(breit, [str(h) for h in lay["hinweise"]], bf)
      for med in ("dymo11355", "ptouch18"):
         lay = EB.anordnen("A-123", dict(EB.STANDARD, medium=med, bauform="AAA", art="wickel", felder=["nummer"]),
                           self.DATEN)
         self.assertIn(breit, [str(h) for h in lay["hinweise"]], med)

   def test_grosse_etiketten_wie_bisher(self):
      from pyalc7t import etiketten_bauform as EB
      lay = EB.anordnen("A-123", self.ES.cfg_fuer("AA", "dymo11352"), self.DATEN)
      self.assertEqual([i["text"] for i in lay["items"] if i["art"] == "text"][:2], ["A-123", "Eneloop Pro"])

   def test_nummer_immer(self):
      """Nummer abgewählt → trotzdem gedruckt; ausgeschaltet → fehlt. / number deselected → printed anyway."""
      from pyalc7t import etiketten_bauform as EB
      cfg = dict(EB.STANDARD, medium="dymo11352", bauform="AA", felder=["kapazitaet"])
      self.assertIn("A-123", [i["text"] for i in EB.anordnen("A-123", cfg, self.DATEN)["items"] if i["art"] == "text"])
      cfg["nummer_immer"] = False
      self.assertNotIn("A-123", [i.get("text") for i in EB.anordnen("A-123", cfg, self.DATEN)["items"]])

   def test_code_weicht_der_nummer(self):
      """Winziges Etikett: Nummer bleibt, Code fällt weg (mit Hinweis). / tiny label: number stays, code goes."""
      from pyalc7t import etiketten_bauform as EB
      cfg = dict(EB.STANDARD, medium="frei", frei_b=10.0, frei_h=8.0, bauform="Pack", art="flach",
                 felder=["nummer"])
      lay = EB.anordnen("A-12345", cfg, self.DATEN)
      self.assertIsNone(lay["code"])
      self.assertTrue(lay["code_weg"])
      self.assertIn("A-12345", [i["text"] for i in lay["items"] if i["art"] == "text"])
      st = EB.felder_status("A-12345", cfg, self.DATEN)
      self.assertEqual((st["nummer"], st["code"]), ("ok", "weg"))

   def test_vorschau_markierung(self):
      """Was nicht paßt, ist „weg“ und erscheint in der Vorschau grau darunter. / misfits are greyed in the preview."""
      from pyalc7t import etiketten_bauform as EB
      from pyalc7t import etiketten_einstellung_dialog as ED
      cfg = dict(EB.STANDARD, medium="zebra25x13", bauform="AAA", art="wickel",
                 felder=["nummer", "name", "kapazitaet", "gemessen", "kaufdatum", "typ"])
      st = EB.felder_status("A-1", cfg, dict(self.DATEN, kaufdatum="03/2024"))
      self.assertIn("weg", st.values())
      self.assertEqual(st["nummer"], "ok")
      img, lay, st2 = ED.vorschau_bild("A-1", cfg, dict(self.DATEN, kaufdatum="03/2024"), 10.0)
      self.assertGreater(img.height(), int(lay["h"] * 10.0))            # graue Zeile darunter / grey line below
      cfg["felder"] = ["nummer"]
      img2, lay2, _ = ED.vorschau_bild("A-1", cfg, self.DATEN, 10.0)
      self.assertEqual(img2.height(), int(round(lay2["h"] * 10.0)))


class Oberflaeche(Basis):
   def test_einstellungen_dialog(self):
      from PySide6 import QtCore
      from pyalc7t import etiketten_bauform_dialog as D
      v = D.VorhandeneDialog(None)
      v.modus.setCurrentIndex(v.modus.findData("zwei"))
      v.immer.setCurrentIndex(v.immer.findData("dymo11353"))
      v.art2.setCurrentIndex(v.art2.findData("dymo11352"))
      v.nummer_immer.setChecked(False)
      for r in range(v.rollen.rowCount()):
         if v.rollen.item(r, 0).text() == GROSS:
            v.rollen.cellWidget(r, 1).setCurrentIndex(v.rollen.cellWidget(r, 1).findData("dymo99010"))
      v.speichern()
      d = self.ES.laden()
      self.assertEqual((d["modus"], d["arten"], d["nummer_immer"]), ("zwei", ["dymo11353", "dymo11352"], False))
      self.assertEqual(d["drucker"][GROSS]["rollen"], ["dymo99010"])
      self.assertNotIn(KLEIN, d["drucker"])                               # leer = CUPS-Vorgabe / empty = CUPS
      self.assertEqual(QtCore.Qt.Checked, QtCore.Qt.Checked)

   def test_tabelle_und_druckauftraege(self):
      from pyalc7t import etiketten_bauform_dialog as D
      from pyalc7t import etiketten_einstellung_dialog as ED
      self.einstellen(modus="zwei", arten=["dymo11353", "dymo11352"])
      t = ED.TabelleDialog(None, None, "AA")
      self.assertEqual(t.tab.rowCount(), len(t.bauformen))
      t.felder.item(0).setCheckState(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.Unchecked)
      t.speichern()
      self.assertIn("AA", self.ES.laden()["bauformen"])
      d = D.BauformDialog(None, ["31", "32", "33"])
      paare = d.paare(["31", "32", "33"])
      self.assertEqual(len(paare), 3)
      auftraege, _infos = d.druckauftraege(paare, "auto")
      self.assertEqual({a["drucker"] for a in auftraege}, {KLEIN, GROSS})
      w = D.LpDruckDialog(d, None, d.cfg(), 3)
      self.assertEqual(w.drucker.itemData(0), "auto")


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

   def hole(self, pfad, daten=None):
      r = urllib.request.Request(self.basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                 method="POST" if daten is not None else "GET")
      r.add_header("Authorization", "Bearer " + TOKEN)
      r.add_header("Content-Type", "application/json")
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read() or b"{}")
      except urllib.error.HTTPError as e:
         return e.code, json.loads(e.read() or b"{}")

   def test_api_rueckfrage_und_einstellungen(self):
      # Maschinenzugang (Token) darf lesen, aber nicht ändern / the token may read but not change
      c, d = self.hole("/api/v1/etikett/einstellungen", {"modus": "bauform"})
      self.assertEqual(c, 403, d)
      self.einstellen(modus="bauform")
      c, d = self.hole("/api/v1/drucker")
      self.assertEqual(c, 200)
      self.assertTrue(d["automatisch"])
      self.assertEqual({x["name"]: x["rollen"] for x in d["drucker"]}, {KLEIN: ["dymo11353"], GROSS: ["dymo11352"]})
      # AA (11355) liegt nirgends → Rückfrage 409 / nowhere → 409
      c, d = self.hole("/api/v1/etikett", {"akkus": ["32"], "drucker": "auto", "rueckfrage": True})
      self.assertEqual((c, d["code"]), (409, "rolle_wechseln"), d)
      q = d["rueckfragen"][0]
      c, d = self.hole("/api/v1/etikett", {"akkus": ["32"], "drucker": "auto", "rueckfrage": True,
                                           "wechsel": [dict(drucker=q["drucker"], soll=q["soll"],
                                                            entscheidung="ignorieren")]})
      self.assertEqual(c, 200, d)
      # alter Client ohne rueckfrage: druckt, Hinweis in der Warteschlange / old client: prints, note in the queue
      c, d = self.hole("/api/v1/etikett", {"akkus": ["32"], "drucker": KLEIN})
      self.assertEqual(c, 200, d)
      c, w = self.hole("/api/v1/etikett/warteschlange")
      self.assertEqual(len(w["hinweise"]), 1)
      c, e = self.hole("/api/v1/etikett/einstellungen")
      self.assertEqual(c, 200)
      self.assertEqual(e["bauformen"]["AAA"]["felder_wirksam"], ["nummer"])
      self.assertEqual({x["name"] for x in e["eingerichtete_drucker"]}, {KLEIN, GROSS})

   def test_webseite_hat_rueckfrage(self):
      r = urllib.request.Request(self.basis + "/lotse")
      with urllib.request.urlopen(r, timeout=10) as a:
         html = a.read()
      for t in (b"etikettApi", b"rolleFragen", b"rolle_wechseln", b"etDruckerOptionen"):
         self.assertIn(t, html)


if __name__ == "__main__":
   unittest.main()
