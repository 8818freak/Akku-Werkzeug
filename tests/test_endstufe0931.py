# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Aufräumversion): gemeinsame Endstufe und Akku-Entnahme – Mathias' Entscheidungen vom 28.12.2026:
#   1. Kachel „Kanal 2 wartet“ nur, solange Kanal 1 wirklich lädt (deutlicher Text); ist Kanal 1 fertig, kein Warten,
#      sondern Rückfrage „Erhaltungsladung auf Kanal 1 beenden und Kanal 2 starten?“.
#   2. Kanal 2 rückt nicht nach, wenn Kanal 1 in Erhaltung geht (Kanal 1 bleibt belegt) – Kachel „wartet vergeblich“.
#   3. Beide fertig: einer wird angeboten, Rückfrage, beide werden beendet.
#   4. Reihenfolge: bester Kanal zuerst, egal ob Gerät an oder aus; Hinweis „Gerät aus“ + Alternative.
#   5. Allgemein über die Gerätebeschreibung (endstufen_paare), nicht als ALC-7000-Sonderfall.
#   6. Hinweis „Akku aus Kanal X entnehmen“.
# Nur künstliche Kanäle mit echten Treibern ohne geöffnete Schnittstelle; eigenes HOME (Scratch).
# 0.9.3.1 (clean-up release): shared output stage and battery removal – Mathias' decisions of 2026-12-28.
import os, sys, types, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *


class K(types.SimpleNamespace):
   """Künstlicher Kanal; unbekannte Felder sind None (für die Kachel). / artificial channel; unknown fields are None."""
   def __getattr__(self, n):
      if n.startswith("__"):
         raise AttributeError(n)
      return None


def kanal(nr, aktiv=False, ak=AKSTAT_KEIN_AKKU, aufz=False, progr=PROG_LADEN, i=0.0, u=1.3):
   return K(kanalnummer=nr, KanStatus=KSTAT_AKTIV if aktiv else KSTAT_INAKTIV, AkStatus=ak, Aufz=aufz, Progr=progr,
            UMess=u, IMess=i, IRichtg=STRR_UNDEF, ILad=0.1, IEntl=0.1, AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.0,
            status=STAT_ENABLED, messwerte=[], akku_nr="", titel="Kanal %d" % nr, schluessel=nr, busy=False,
            Beschreibung="", CLad=0.0, CEntl=0.0, ph_liste=[], akku_anzeige="")


def setze(w, aktiv, ak, aufz=False, progr=None, i=None):
   w.KanStatus = KSTAT_AKTIV if aktiv else KSTAT_INAKTIV
   w.AkStatus, w.Aufz = ak, aufz
   if progr is not None:
      w.Progr = progr
   if i is not None:
      w.IMess = i


ERHALTUNG = dict(aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_LADEN, i=0.03)
LAEUFT = dict(aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True, progr=PROG_LADEN, i=1.0)


def geraet(kan, nr=1, co=None, name="A7"):
   from pyalc7t import treiber
   co = co or treiber.Alc7000Treiber("kein-port-0931e")
   g = types.SimpleNamespace(nr=nr, name=name, status=STAT_ENABLED, commthread=object(), treibertest=None,
                             commobject=co, kanaele=kan, modell="alc7000", port="kein-port-0931e")
   for w in kan.values():
      w.alc7t = g
   return g


def akku_anlegen(nr, cnenn, name):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, AKKU_TYP_NIMH, 1, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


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
      cls.a = akku_anlegen("E0931", 1.6, "Eneloop AA 1600 (E0931)")
      cls.gross = akku_anlegen("E0931G", 6.0, "NiMH C 6000 (E0931)")

   def frage_patchen(self, antwort):
      from PySide6 import QtWidgets
      fragen = []
      alt = QtWidgets.QMessageBox.question
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2]), antwort)[1])
      self.addCleanup(setattr, QtWidgets.QMessageBox, "question", alt)
      return fragen


# ------------------------------------------------------------------------------------- Punkt 1/2: Kachel „wartet“
class KachelWarten(Basis):

   def kachel(self, **k1):
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      setze(kan[2], True, AKSTAT_AKKU_ANG, aufz=True, i=0.0)        # Kanal 2 gestartet, bekommt keinen Strom
      if k1:
         setze(kan[1], k1["aktiv"], k1["ak"], aufz=k1.get("aufz", False), progr=k1["progr"], i=k1["i"])
      return kan, kachel.Kachel(kan[2])

   def test_wartet_nur_solange_partner_laedt(self):
      from pyalc7t import kachel
      kan, t = self.kachel(**LAEUFT)
      self.assertEqual(kachel.endstufe_warten(kan[2]), (kan[1], "wartet"))
      t._refresh()
      self.assertIn("Kanal 2 wartet: Kanal 1 und Kanal 2 teilen sich eine Endstufe – startet von selbst, sobald "
                    "Kanal 1 fertig ist", t.warnung.text())
      self.assertEqual(t.zustand.text(), "wartet")
      self.assertIsNone(t._wartet_auf)

   def test_partner_in_erhaltung_kein_nachruecken(self):
      """Punkt 2: geht Kanal 1 in die Erhaltung, rückt Kanal 2 nicht nach – kein „startet von selbst“ mehr, sondern
      „wartet vergeblich“ mit Verweis zum Beenden. / item 2: channel 2 does not move up – "waiting in vain"."""
      from pyalc7t import kachel, empfehlung as EMP
      kan, t = self.kachel(**ERHALTUNG)
      self.assertEqual(kachel.endstufe_warten(kan[2]), (kan[1], "vergeblich"))
      self.assertIs(EMP.ladeteil_sperre(kan[2]), kan[1], "Kanal 1 bleibt belegt / channel 1 stays busy")
      t._refresh()
      self.assertIn("wartet vergeblich", t.warnung.text())
      self.assertIn("partner_beenden", t.warnung.text())
      self.assertNotIn("startet von selbst", t.warnung.text())
      self.assertIs(t._wartet_auf, kan[1])
      # Verweis: Rückfrage, „Nein“ → nichts; „Ja“ → Kanal 1 beenden / link: question, no → nothing, yes → end channel 1
      from PySide6 import QtWidgets
      gestoppt = []
      kan[1].do_stop = lambda cb=None: gestoppt.append(1) or True
      fragen = self.frage_patchen(QtWidgets.QMessageBox.No)
      t._warnung_link("partner_beenden")
      self.assertEqual(gestoppt, [])
      self.assertIn("Erhaltungsladung auf Kanal 1 beenden", fragen[0])
      self.assertIn("Akku aus Kanal 1 entnehmen", fragen[0])
      self.frage_patchen(QtWidgets.QMessageBox.Yes)
      t._warnung_link("partner_beenden")
      self.assertEqual(gestoppt, [1])

   def test_ohne_partner_kein_warten(self):
      from pyalc7t import kachel
      kan, t = self.kachel()
      self.assertEqual(kachel.endstufe_warten(kan[2]), (None, None))
      self.assertEqual(kachel.endstufe_warten(kan[3]), (None, None), "3/4 laufen gleichzeitig / run together")

   def test_kachelstart_partner_fertig_fragt_und_stoppt(self):
      from PySide6 import QtWidgets
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      setze(kan[1], **dict(ERHALTUNG, aufz=False))
      setze(kan[2], False, AKSTAT_AKKU_ANG)
      kan[2].akku_nr = "E0931"
      kan[2].akku_vor_start = lambda: "E0931"
      ablauf = []

      def stop(cb=None):
         ablauf.append("stop1"); kan[1].KanStatus = KSTAT_INAKTIV
         if cb:
            cb(True)
         return True
      kan[1].do_stop = stop
      kan[2].do_start = lambda fertig=None, soll_progr=None: ablauf.append("start2") or True
      t = kachel.Kachel(kan[2])
      t._wahl = None
      fragen = self.frage_patchen(QtWidgets.QMessageBox.No)
      t.do_start()
      self.assertEqual(ablauf, [])
      self.assertIn("Erhaltungsladung auf Kanal 1 beenden und Kanal 2 starten?", fragen[0])
      self.frage_patchen(QtWidgets.QMessageBox.Yes)
      t.do_start()
      self.assertEqual(ablauf, ["stop1", "start2"])
      # Partner lädt wirklich → ohne Rückfrage starten, Kanal 2 wartet im Gerät
      # partner really charging → start without a question, channel 2 waits in the device
      ablauf.clear()
      setze(kan[1], **LAEUFT)
      fragen = self.frage_patchen(QtWidgets.QMessageBox.No)
      t.do_start()
      self.assertEqual((ablauf, fragen), (["start2"], []))


# ------------------------------------------------------------------------------------- Punkt 6: Akku entnehmen
class Entnehmen(Basis):

   def test_kachel_hinweis_nach_ende(self):
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      t = kachel.Kachel(kan[1])
      setze(kan[1], **ERHALTUNG)
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text(), "Erhaltung läuft noch / trickle still running")
      setze(kan[1], False, AKSTAT_AKKU_VOLL)                     # beendet, Akku steckt / ended, battery inserted
      t._refresh()
      self.assertIn("Akku aus Kanal 1 entnehmen – er wird nicht mehr geladen", t.warnung.text())
      self.assertIn("entladen", t.warnung.toolTip())
      setze(kan[1], False, AKSTAT_KEIN_AKKU)                     # entnommen / removed
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text())
      setze(kan[1], False, AKSTAT_AKKU_ANG)                      # neuer Akku eingelegt, noch kein Lauf
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text(), "frisch eingelegt / freshly inserted")

   def test_englisch(self):
      from pyalc7t import texte as T
      self.assertEqual(T.t("kachel0931.entnehmen", "en", titel="channel 1"),
                       "Remove the battery from channel 1 – it is no longer being charged")
      self.assertIn("remove the battery from channel 1",
                    T.uebersetzen("Kanal 2 teilt sich eine Endstufe mit Kanal 1 (Erhaltungsladung) – sie wird vor dem "
                                  "Start beendet, danach Akku aus Kanal 1 entnehmen", "en").lower())


# ------------------------------------------------------------------------------------- Punkt 1/3: Lotse
class LotseEndstufe(Basis):

   def lage(self, k1=None, k2=None, k3=LAEUFT, k4=LAEUFT):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      for k, z in ((1, k1), (2, k2), (3, k3), (4, k4)):
         if z:
            setze(kan[k], **{x: y for x, y in z.items()})
      g = geraet(kan)
      return kan, g, [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def test_beide_fertig_nur_einer(self):
      from pyalc7t import lotse as L
      kan, g, sicht = self.lage(k1=ERHALTUNG, k2=ERHALTUNG)
      e = L.bewerten(self.a, "voll", sicht)
      x = {y["kanal"]: y for y in e["alle"]}
      self.assertEqual(e["vorschlag"]["kanal"], 1)
      self.assertFalse(x[1]["belegt"])
      self.assertTrue(x[2]["belegt"])
      self.assertIn("Kanal 2 und Kanal 1 teilen sich eine Endstufe und sind beide fertig – angeboten wird nur Kanal 1",
                    x[2]["hinweise"])
      self.assertIn("Kanal 1 und Kanal 2 teilen sich eine Endstufe und sind beide fertig – vor dem Start wird auf "
                    "beiden beendet, danach Akku aus Kanal 2 entnehmen", x[1]["hinweise"])
      self.assertNotIn(2, [y["kanal"] for y in e["alternativen"]])
      # Englisch / English
      from pyalc7t import api_texte as AT
      e = AT.lotse_en(L.bewerten(self.a, "voll", sicht))
      x2 = next(y for y in e["alle"] if y["kanal"] == 2)
      self.assertIn("only channel 1 is offered", " ".join(x2["hinweise"]).lower())

   def _dialog(self, sicht_geraet, antwort):
      from PySide6 import QtWidgets
      from pyalc7t import lotse_dialog as LD, lotse_quelle as LQ
      ablauf = []
      fragen = self.frage_patchen(antwort)

      def starten(k, a, prog, ilad, ientl, fertig, profil_text="Ladelotse"):
         ablauf.append(("start", k.kanalnummer, k.KanStatus))
         fertig(False, "Testende")
         return True
      alt = LQ.programmieren_und_starten
      LQ.programmieren_und_starten = starten
      self.addCleanup(setattr, LQ, "programmieren_und_starten", alt)
      for w in sicht_geraet.kanaele.values():
         def stop(cb=None, w=w):
            ablauf.append(("stop", w.kanalnummer)); w.KanStatus = KSTAT_INAKTIV
            if cb:
               cb(True)
            return True
         w.do_stop = stop
      d = LD.LotseDialog(types.SimpleNamespace(geraete=[sicht_geraet], ui=None))
      d.show()
      self.addCleanup(d.close)
      d.nummer.setText("E0931"); d.akku_laden()
      d.zweck_waehlen("voll")
      return d, ablauf, fragen

   def test_dialog_beide_fertig_stoppt_beide(self):
      from PySide6 import QtWidgets
      from pyalc7t import lotse as L
      kan, g, _s = self.lage(k1=ERHALTUNG, k2=ERHALTUNG)
      meld = []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      d, ablauf, fragen = self._dialog(g, QtWidgets.QMessageBox.Yes)
      self.assertEqual(d.wahl["kanal"], 1)
      d.pruefen(); self.assertTrue(d.pruef_ok, d.pruef_text.text())
      d.leg_los()
      self.assertEqual(len(fragen), 1)
      self.assertIn("Erhaltungsladung auf beiden beenden und auf A7 · Kanal 1 starten?", fragen[0])
      self.assertIn("Akku aus A7 · Kanal 2 entnehmen", fragen[0])
      self.assertEqual(ablauf, [("stop", 2), ("stop", 1), ("start", 1, KSTAT_INAKTIV)])
      self.assertTrue(any("Akku aus A7 · Kanal 2 entnehmen" in m for m in meld), meld)

   def test_dialog_partner_fertig_fragt_statt_warten(self):
      from PySide6 import QtWidgets
      kan, g, _s = self.lage(k1=ERHALTUNG)
      d, ablauf, fragen = self._dialog(g, QtWidgets.QMessageBox.No)
      x2 = next(x for x in d.erg["alle"] if x["kanal"] == 2)
      self.assertFalse(x2["belegt"])
      d.wahl = x2; d._kanal_zeigen()
      d.pruefen(); self.assertTrue(d.pruef_ok, d.pruef_text.text())
      d.leg_los()                                                          # „Nein“ / "no"
      self.assertEqual(ablauf, [])
      self.assertIn("Erhaltungsladung auf A7 · Kanal 1 beenden und A7 · Kanal 2 starten?", fragen[0])
      self.frage_patchen(QtWidgets.QMessageBox.Yes)
      setze(kan[1], **ERHALTUNG)
      d.pruefen(); d.leg_los()
      self.assertEqual(ablauf, [("stop", 1), ("start", 2, KSTAT_INAKTIV)], "eigener Kanal bleibt / own stays")

   def test_partner_laedt_bleibt_belegt(self):
      from pyalc7t import lotse as L
      kan, g, sicht = self.lage(k1=LAEUFT, k3=None, k4=None)
      x2 = next(x for x in L.bewerten(self.a, "voll", sicht)["alle"] if x["kanal"] == 2)
      self.assertTrue(x2["belegt"], "Lotse wartet mit / pilot waits")


# ------------------------------------------------------------------------------------- Punkt 4: Gerät an/aus
class AnAus(Basis):

   def sicht(self, k1, k3=None):
      from pyalc7t import lotse as L, treiber
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[1], **k1)
      if k3:
         setze(kan[3], **k3)
      setze(kan[4], **LAEUFT)
      g = geraet(kan)
      kan2 = {k: kanal(k) for k in (1, 2, 3, 4)}
      g2 = geraet(kan2, nr=2, name="A7b")
      return [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True),
              L.Geraetesicht("g2", 2, "A7b", g2.commobject, kan2, False, True, merken="eigen")]

   def test_fertiger_bester_kanal_vor_ausgeschaltetem(self):
      """Kanal 1 (fertig) am eingeschalteten Gerät ist so gut wie Kanal 1 am ausgeschalteten → kein „besser wäre“.
      channel 1 (finished) on the switched-on device is as good as channel 1 on the switched-off one → no hint."""
      from pyalc7t import lotse as L
      e = L.bewerten(self.gross, "voll", self.sicht(ERHALTUNG, LAEUFT), ausgeschaltete=True)
      self.assertEqual((e["vorschlag"]["gid"], e["vorschlag"]["kanal"]), ("g1", 1))
      self.assertIsNone(e["nicht_verbunden_besser"])

   def test_ausgeschaltetes_besser_mit_alternative(self):
      from pyalc7t import lotse as L
      e = L.bewerten(self.gross, "voll", self.sicht(LAEUFT), ausgeschaltete=True)
      nv = e["nicht_verbunden_besser"]
      self.assertIsNotNone(nv)
      self.assertEqual((nv["gid"], nv["kanal"]), ("g2", 1))
      self.assertEqual(e["vorschlag"]["gid"], "g1", "Alternative am eingeschalteten Gerät / alternative")
      self.assertLess(nv["rang"], e["vorschlag"]["rang"])
      from pyalc7t import texte as T
      self.assertIn("Gerät ist aus", T.t("lotse_dlg.nv_besser", "de", titel="x", programm="y", dauer="z",
                                          aufforderung="a"))
      self.assertEqual(T.t("lotse_dlg.nv_auch", "de"), "An einem eingeschalteten Gerät geht auch:")


# ------------------------------------------------------------------------------------- Punkt 5: Gerätebeschreibung
class Geraetebeschreibung(Basis):

   def test_paare_aus_toml(self):
      """Gekoppelt sind genau die Geräte mit endstufen_paare in der Treiberdatei. / exactly the devices with pairs."""
      import glob
      from pyalc7t import treiberdatei
      ordner = os.path.join(os.path.dirname(__file__), "..", "src", "pyalc7t", "treiber")
      paare = {}
      for f in sorted(glob.glob(os.path.join(ordner, "*.toml"))):
         try:
            b = treiberdatei.laden(f) if hasattr(treiberdatei, "laden") else None
         except Exception:
            b = None
         if b is not None and getattr(b, "endstufen", None):
            paare[os.path.basename(f)] = dict(b.endstufen)
      self.assertEqual(sorted(paare), ["alc7000.toml", "alm7010.toml", "alm9010.toml"])
      for n in paare:
         self.assertEqual(paare[n], {1: 2, 2: 1})

   def test_kein_sonderfall_im_code(self):
      from pyalc7t import treiber
      self.assertFalse(hasattr(treiber.Alc7000Treiber, "ladeteil_paar"))


if __name__ == "__main__":
   unittest.main()
