# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Aufräumversion): zwei Ladelotse-Fehler.
#   1. Ein fertiger Kanal in Erhaltungsladung (bzw. Entladeende) galt als belegt. Jetzt: empfehlung.fertig() – nur
#      wenn der Treiber sicher sagen kann, daß der letzte Schritt erreicht ist (mehrstufige Programme melden
#      „voll“/„leer“ zeitweise auch mitten im Ablauf). Lotse schlägt ihn vor (Hinweis), das Fenster fragt vor dem
#      Start „beenden und hier starten?“ und stoppt erst, die Schnittstelle lehnt ab.
#   2. Das Lotsenfenster bewertet die Kanäle im 3-s-Takt neu (nur bei geänderter Belegung, Auswahl und überstimmte
#      Ströme bleiben, keine Rückfrage).
# Nur künstliche Kanäle (SimpleNamespace) mit dem echten ALC-7000-Treiber ohne geöffnete Schnittstelle; eigenes HOME.
# 0.9.3.1 (clean-up release): two charging pilot bugs – finished channel in trickle charge counted as busy; the pilot
# window did not refresh the channels. Only artificial channels with the real ALC 7000 driver (port never opened).
import json, os, sys, types, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-0931-abcdef"


def akku_anlegen(nr, typ, zellen, cnenn, name):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


def kanal(nr, co=None, aktiv=False, ak=AKSTAT_KEIN_AKKU, aufz=False, progr=PROG_LADEN, u=0.0):
   """Künstlicher Kanal wie cls_kanal (nur die Felder, die Lotse/Empfehlung lesen). / artificial channel."""
   w = types.SimpleNamespace(kanalnummer=nr, KanStatus=KSTAT_AKTIV if aktiv else KSTAT_INAKTIV, AkStatus=ak,
                             Aufz=aufz, Progr=progr, UMess=u, IMess=0.0, IRichtg=STRR_UNDEF, ILad=0.1, IEntl=0.1,
                             AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.0, status=STAT_ENABLED, messwerte=[],
                             akku_nr="", titel="Kanal %d" % nr)
   if co is not None:
      w.alc7t = types.SimpleNamespace(commobject=co)
   return w


def setze(w, aktiv, ak, aufz=False, progr=None, u=None):
   w.KanStatus = KSTAT_AKTIV if aktiv else KSTAT_INAKTIV
   w.AkStatus, w.Aufz = ak, aufz
   if progr is not None:
      w.Progr = progr
   if u is not None:
      w.UMess = u


def alc7000():
   """Echter ALC-7000-Treiber, Schnittstelle nie geöffnet. / real ALC 7000 driver, port never opened."""
   from pyalc7t import treiber
   return treiber.Alc7000Treiber("kein-port-0931")


def geraet(kanaele):
   """Gerät wie im Programmfenster (für lotse.aus_app). / device as in the window (for lotse.aus_app)."""
   co = alc7000()
   g = types.SimpleNamespace(nr=1, name="A7", status=STAT_ENABLED, commthread=object(), treibertest=None,
                             commobject=co, kanaele=kanaele, modell="alc7000", port="kein-port-0931")
   for w in kanaele.values():
      w.alc7t = g
   return g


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
      cls.a = akku_anlegen("T0931", AKKU_TYP_NIMH, 1, 1.6, "Eneloop AA 1600 (0931)")


# ----------------------------------------------------------------------------------------------- (a) fertig/belegt
class Fertig(Basis):

   def test_alc7000_einstufig_fertig(self):
      from pyalc7t import empfehlung as EMP
      co = alc7000()
      for progr, ak in ((PROG_LADEN, AKSTAT_AKKU_VOLL), (PROG_ENTLADEN_LADEN, AKSTAT_AKKU_VOLL),
                        (PROG_ENTLADEN, AKSTAT_AKKU_LEER)):
         w = kanal(1, co, aktiv=True, ak=ak, progr=progr)
         self.assertTrue(EMP.fertig(w), (progr, ak))
         self.assertTrue(EMP.belegt(w), "belegt() bleibt unverändert / stays unchanged")

   def test_alc7000_mehrstufig_mitten_drin_nicht_fertig(self):
      from pyalc7t import empfehlung as EMP
      co = alc7000()
      for progr in (PROG_TEST, PROG_REFRESH, PROG_ZYKLISCH, PROG_WARTUNG, PROG_FORMIEREN, PROG_LAGERN, PROG_UNKNOWN):
         for ak in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
            w = kanal(1, co, aktiv=True, ak=ak, progr=progr)
            self.assertFalse(EMP.fertig(w), (progr, ak))
            self.assertTrue(EMP.belegt(w))
      # Zwischenstand „leer“ nach dem Entladen von Entladen/Laden / "empty" between the steps of discharge/charge
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_LEER, progr=PROG_ENTLADEN_LADEN)))
      # „voll“ beim reinen Entladen paßt nicht / "full" with plain discharge does not fit
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN)))

   def test_aufzeichnung_inaktiv_angeschlossen_nicht_fertig(self):
      from pyalc7t import empfehlung as EMP
      co = alc7000()
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_VOLL, aufz=True)))
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=False, ak=AKSTAT_AKKU_VOLL)))
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_ANG)))
      self.assertFalse(EMP.fertig(None))

   def test_alc8xxx_stufe(self):
      from pyalc7t import empfehlung as EMP
      from pyalc7t.treiber_alc8xxx import Alc8xxxTreiber
      ns = types.SimpleNamespace(_stufe={})
      co = types.SimpleNamespace(vorgang_fertig=types.MethodType(Alc8xxxTreiber.vorgang_fertig, ns))
      ns._stufe[1] = 0x70                    # Erhaltungsladung / trickle charge
      for progr in (PROG_LADEN, PROG_TEST, PROG_ZYKLISCH, PROG_REFRESH):
         self.assertTrue(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=progr)), progr)
      ns._stufe[1] = 0x20                    # Pause/Warten zwischen den Schritten / pause between steps
      self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_TEST)))
      ns._stufe[1] = 0xB0                    # Entladen beendet / discharge ended
      self.assertTrue(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_LEER, progr=PROG_ENTLADEN)))
      for progr in (PROG_ENTLADEN_LADEN, PROG_TEST, PROG_ZYKLISCH):
         self.assertFalse(EMP.fertig(kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_LEER, progr=progr)), progr)

   def test_unbekannter_treiber_und_pflege_vorsichtig(self):
      from pyalc7t import empfehlung as EMP, pflege
      # ALM, MC3000, ohne Treiber: nicht bestimmbar → belegt wie bisher / not determinable → busy as before
      self.assertFalse(EMP.fertig(kanal(1, types.SimpleNamespace(), aktiv=True, ak=AKSTAT_AKKU_VOLL)))
      self.assertFalse(EMP.fertig(kanal(1, None, aktiv=True, ak=AKSTAT_AKKU_VOLL)))
      w = kanal(1, alc7000(), aktiv=True, ak=AKSTAT_AKKU_VOLL)
      w.schluessel = 1
      alt = pflege.zustand
      pflege.zustand = lambda k: {"kette": [PROG_LADEN, PROG_ENTLADEN_LADEN]}
      try:
         self.assertFalse(EMP.fertig(w), "Pflege steuert den Kanal / care chain steers the channel")
      finally:
         pflege.zustand = alt


# ----------------------------------------------------------------------------------------------- (b) bewerten
class Bewerten(Basis):

   def lage(self):
      co = alc7000()
      # DE: 0.9.3.1 (Kanal 1/2 = ein Ladeteil): Kanal 2 ist leer, aber durch den fertigen Kanal 1 blockiert; Kanal 4
      #     läuft, sonst wäre er als ganz freier Kanal erste Wahl (siehe Ladeteil.test_freier_kanal_bleibt_erste_wahl).
      # EN: 0.9.3.1 (channels 1/2 = one section): channel 2 is empty but blocked by the finished channel 1; channel 4
      #     runs, else it would be first choice as a completely free channel.
      kan = {1: kanal(1, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_LADEN, u=1.45),   # fertig (Erhaltung)
             2: kanal(2),                                                                # blockiert / blocked
             3: kanal(3, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_TEST, u=1.4),      # Test mitten drin
             4: kanal(4, aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True, u=1.3)}             # läuft / running
      from pyalc7t import lotse as L
      eltern = types.SimpleNamespace(commobject=co, kanaele=kan)
      for w in kan.values():
         w.alc7t = eltern
      return [L.Geraetesicht("g1", 1, "A7", co, kan, True, True)]

   def test_erhaltungskanal_wird_vorgeschlagen(self):
      from pyalc7t import lotse as L
      e = L.bewerten(self.a, "voll", self.lage())
      v = e["vorschlag"]
      self.assertIsNotNone(v, e["ungeeignet"])
      self.assertEqual((v["gid"], v["kanal"]), ("g1", 1))
      self.assertFalse(v["belegt"])
      self.assertFalse(v["akku_eingelegt"], "der alte Akku steckt noch / the old battery is still inserted")
      self.assertIn("Erhaltungsladung läuft – vor dem Start beenden", v["hinweise"])
      bel = {x["kanal"]: x["belegt"] for x in e["alle"]}
      # 0.9.3.1 (Mathias): Kanal 2 wartet nicht, wenn Kanal 1 fertig ist – frei, aber hinter Kanal 1 (Rückfrage)
      # 0.9.3.1: channel 2 does not wait if channel 1 has finished – free, but behind channel 1 (question)
      self.assertEqual(bel, {1: False, 2: False, 3: True, 4: True})
      # Feldnamen unverändert: gleiche Schlüssel wie beim freien Kanal 4 (keine neuen Felder)
      # field names unchanged: same keys as the free channel 4 (no new fields)
      k4 = next(x for x in e["alle"] if x["kanal"] == 4)
      self.assertEqual(set(v) - {"gruende_schlechter"}, set(k4) - {"gruende_schlechter"})
      self.assertNotIn("fertig", v)
      # Englisch über die Schnittstelle / English via the interface
      from pyalc7t import api_texte as AT
      AT.lotse_en(e)
      self.assertIn("maintenance charge running – end it before starting", e["vorschlag"]["hinweise"])

   def test_entladeende_hinweis(self):
      from pyalc7t import lotse as L
      g = self.lage()
      setze(g[0].kanaele[1], True, AKSTAT_AKKU_LEER, progr=PROG_ENTLADEN)
      v = L.bewerten(self.a, "voll", g)["vorschlag"]
      self.assertEqual(v["kanal"], 1)
      self.assertIn("Entladen fertig, Kanal noch aktiv – vor dem Start beenden", v["hinweise"])

   def test_api_feldsatz_wie_vorher(self):
      """Antwort von /lotse/vorschlag: dieselben Felder für fertige wie für freie Kanäle (gegen test_api085).
      the /lotse/vorschlag answer: the same fields for finished as for free channels."""
      from pyalc7t import lotse as L, httpdienst as H, zustand as Z
      lage = self.lage()

      class Quelle(object):
         programmiert = True

         def bewerten(self, a, zweck):
            return L.bewerten(a, zweck, lage)

         def einstellen(self, *a):
            return []
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=False, drucken=False))
      srv.starten(); self.addCleanup(srv.stoppen)
      z.lotse = Quelle()
      r = urllib.request.Request("http://127.0.0.1:%d/api/v1/lotse/vorschlag?akku=T0931&zweck=voll" % srv.port())
      r.add_header("Authorization", "Bearer " + TOKEN)
      with urllib.request.urlopen(r, timeout=10) as a:
         d = json.loads(a.read())
      v = d["vorschlag"]
      self.assertEqual(v["kanal"], 1)
      k4 = next(x for x in d["alle"] if x["kanal"] == 4)
      self.assertEqual(set(v) - {"gruende_schlechter"}, set(k4) - {"gruende_schlechter"})


# ----------------------------------------------------------------------------------------------- (c) Startwege
class Startwege(Basis):

   def test_api_start_lehnt_ab(self):
      from pyalc7t import lotse_quelle as LQ, httpdienst as H, zustand as Z
      kan = {1: kanal(1, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_LADEN, u=1.45)}
      g = geraet(kan)
      gestoppt = []
      kan[1].do_stop = lambda cb=None: gestoppt.append(1)
      alc = types.SimpleNamespace(geraete=[g])
      q = LQ.AppQuelle(alc, lambda fn: fn())
      ok, text = q.starten("T0931", "voll", "g1", 1)
      self.assertFalse(ok)
      self.assertIn("erst Erhaltungsladung beenden", text)
      self.assertEqual(gestoppt, [], "über die Schnittstelle nie stoppen / never stop via the interface")
      # über HTTP: gleiche Felder (ok, meldung), englisch übersetzt / via HTTP: same fields, translated
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=True, webseite=False, drucken=False))
      srv.starten(); self.addCleanup(srv.stoppen)
      z.lotse = q
      for sprache, erwartet in (("", "erst Erhaltungsladung beenden"),
                                ("?lang=en", "end the maintenance charge first")):
         r = urllib.request.Request("http://127.0.0.1:%d/api/v1/lotse/start%s" % (srv.port(), sprache),
                                    data=json.dumps(dict(akku="T0931", zweck="voll", geraet="g1", kanal=1,
                                                         bestaetigt=True)).encode(), method="POST")
         r.add_header("Authorization", "Bearer " + TOKEN)
         try:
            with urllib.request.urlopen(r, timeout=10) as a:
               code, d = a.status, json.loads(a.read())
         except urllib.error.HTTPError as x:
            code, d = x.code, json.loads(x.read() or b"{}")
         self.assertEqual(code, 409, d)
         self.assertEqual(set(d), {"ok", "meldung"})
         self.assertFalse(d["ok"])
         self.assertIn(erwartet, d["meldung"])
      self.assertEqual(gestoppt, [])
      # Dienst ohne Bildschirm ebenso / headless service likewise
      dienst = types.SimpleNamespace(faeden=[types.SimpleNamespace(gid="g1", kanaele=kan)])
      dq = LQ.DienstQuelle(dienst)
      dq.geraete = lambda: LQ.L.aus_app(alc)
      ok, text = dq.starten("T0931", "voll", "g1", 1)
      self.assertFalse(ok)
      self.assertIn("erst Erhaltungsladung beenden", text)
      self.assertEqual(gestoppt, [])

   def test_dialog_fragt_stoppt_und_startet(self):
      from PySide6 import QtWidgets
      from pyalc7t import lotse_dialog as LD, lotse_quelle as LQ
      kan = {1: kanal(1, aktiv=True, ak=AKSTAT_AKKU_VOLL, progr=PROG_LADEN, u=1.3),
             2: kanal(2, u=1.3),                      # durch Kanal 1 blockiert / blocked by channel 1
             3: kanal(3, aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True, u=1.3),
             4: kanal(4, aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True, u=1.3)}
      g = geraet(kan)
      ablauf = []

      def do_stop(cb=None):
         ablauf.append(("stop", kan[1].KanStatus))
         kan[1].KanStatus = KSTAT_INAKTIV               # wie cls_kanal.do_stop / like cls_kanal.do_stop
         if cb:
            cb(True)
         return True
      kan[1].do_stop = do_stop

      def starten(k, a, prog, ilad, ientl, fertig, profil_text="Ladelotse"):
         ablauf.append(("start", k.kanalnummer, k.KanStatus, prog))
         fertig(False, "Testende")
         return True
      fragen = []
      alt_q, alt_s = QtWidgets.QMessageBox.question, LQ.programmieren_und_starten
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2]),
                                                                       QtWidgets.QMessageBox.Yes)[1])
      LQ.programmieren_und_starten = starten
      try:
         d = LD.LotseDialog(types.SimpleNamespace(geraete=[g], ui=None))
         d.show()
         d.nummer.setText("T0931"); d.akku_laden()
         d.zweck_waehlen("voll")
         self.assertEqual((d.wahl["gid"], d.wahl["kanal"]), ("g1", 1))
         self.assertIn("Erhaltungsladung", d.kanaltext.text())
         d.pruefen()
         self.assertTrue(d.pruef_ok, d.pruef_text.text())
         d.leg_los()
         self.assertEqual(len(fragen), 1, fragen)
         self.assertIn("Erhaltungsladung beenden und hier starten?", fragen[0])
         self.assertEqual(ablauf, [("stop", KSTAT_AKTIV), ("start", 1, KSTAT_INAKTIV, PROG_LADEN)])
         self.assertFalse(d._beschaeftigt)
         # „Nein“ → weder stoppen noch starten / "no" → neither stop nor start
         ablauf.clear(); fragen.clear()
         setze(kan[1], True, AKSTAT_AKKU_VOLL, progr=PROG_LADEN)
         QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2]),
                                                                          QtWidgets.QMessageBox.No)[1])
         d.pruefen(); d.leg_los()
         self.assertEqual(len(fragen), 1)
         self.assertEqual(ablauf, [])
         d.close()
      finally:
         QtWidgets.QMessageBox.question, LQ.programmieren_und_starten = alt_q, alt_s


# ----------------------------------------------------------------------------------------------- (d) Takt im Fenster
class Takt(Basis):

   def test_neu_bewerten_behaelt_auswahl_und_stroeme(self):
      from PySide6 import QtWidgets
      from pyalc7t import lotse_dialog as LD, lotse as L
      kan = {k: kanal(k, u=1.3) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      fragen = []
      alt_q = QtWidgets.QMessageBox.question
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2]),
                                                                       QtWidgets.QMessageBox.Yes)[1])
      zaehler = []
      alt_b = L.bewerten

      def bewerten(*a, **k):
         zaehler.append(1)
         return alt_b(*a, **k)
      try:
         d = LD.LotseDialog(types.SimpleNamespace(geraete=[g], ui=None))
         d.show()
         d.nummer.setText("T0931"); d.akku_laden()
         d.zweck_waehlen("leer_voll")
         fragen_vorher = len(fragen)
         self.assertEqual((d.wahl["gid"], d.wahl["kanal"]), ("g1", 1))
         d.ilad.setValue(0.333)                              # Nutzer überstimmt / user overrides
         self.assertTrue(d._stroeme_ueberstimmt)
         L.bewerten = bewerten
         # unveränderte Lage: kein neues bewerten / unchanged situation: no new rating
         d._melde_timer.timeout.emit()
         self.assertEqual(zaehler, [])
         # Kanal 3 wird belegt → Liste neu, Auswahl und Strom bleiben / channel 3 busy → list new, choice and current stay
         setze(kan[3], True, AKSTAT_AKKU_ANG, aufz=True)
         d._melde_timer.timeout.emit()
         self.assertEqual(len(zaehler), 1)
         texte = [d.andere.itemText(i) for i in range(d.andere.count())]
         self.assertTrue(any("Kanal 3" in t and "belegt" in t for t in texte), texte)
         self.assertEqual((d.wahl["gid"], d.wahl["kanal"]), ("g1", 1))
         self.assertAlmostEqual(d.ilad.value(), 0.333, places=3)
         self.assertEqual(len(fragen), fragen_vorher, "keine Leer→voll-Rückfrage / no empty→full question")
         # gewählter Kanal 1 wird belegt → neuer Vorschlag mit Hinweis; Kanal 2 teilt den Ladeteil (0.9.3.1) und ist
         # damit auch belegt, also Kanal 4 / chosen channel busy → new suggestion + note; channel 2 shares the section
         # (0.9.3.1) and is busy too, so channel 4
         setze(kan[1], True, AKSTAT_AKKU_ANG, aufz=True)
         d._melde_timer.timeout.emit()
         self.assertEqual((d.wahl["gid"], d.wahl["kanal"]), ("g1", 4))
         self.assertIn("inzwischen belegt", d.kanaltext.text())
         self.assertFalse(d.pruef_ok)
         # Kanal 1 in Erhaltungsladung → wieder frei in der Liste, Auswahl Kanal 4 bleibt
         # channel 1 in trickle charge → free again in the list, choice channel 4 stays
         setze(kan[1], True, AKSTAT_AKKU_VOLL, progr=PROG_LADEN)
         d._melde_timer.timeout.emit()
         texte = [d.andere.itemText(i) for i in range(d.andere.count())]
         self.assertFalse(any("Kanal 1" in t and "belegt" in t for t in texte), texte)
         self.assertEqual(d.wahl["kanal"], 4)
         # bestandene Prüfung bleibt beim Nachbewerten / a passed check stays on re-rating
         d.pruefen()
         self.assertTrue(d.pruef_ok, d.pruef_text.text())
         wert = d.ilad.value()
         setze(kan[1], True, AKSTAT_AKKU_ANG, aufz=True)
         d._melde_timer.timeout.emit()
         self.assertTrue(d.pruef_ok)
         self.assertAlmostEqual(d.ilad.value(), wert, places=3)
         # während einer Rückfrage/eines Starts nichts tun / nothing while a question or start is running
         n = len(zaehler)
         d._beschaeftigt = True
         setze(kan[1], False, AKSTAT_KEIN_AKKU)
         d._melde_timer.timeout.emit()
         self.assertEqual(len(zaehler), n)
         d._beschaeftigt = False
         d.close()
      finally:
         QtWidgets.QMessageBox.question = alt_q
         L.bewerten = alt_b


# ----------------------------------------------------------------------------------------------- (e) Ladeteil 1/2
# DE: 0.9.3.1: Beim ALC 7000 sind Kanal 1 und 2 ein Ladeteil (entweder 1 oder 2, Mathias am Gerät 28.12.2026);
#     Kanal 3/4 laufen gleichzeitig mit gemeinsamer Stromgrenze. / EN: 0.9.3.1: on the ALC 7000 channels 1 and 2 are
#     one charging section (either 1 or 2); channels 3/4 run at the same time with a shared current limit.
class Ladeteil(Basis):

   def lage(self, **zustand):
      from pyalc7t import lotse as L
      co = alc7000()
      kan = {k: kanal(k, u=1.3) for k in (1, 2, 3, 4)}
      for k, (aktiv, ak, aufz, progr) in zustand.items():
         setze(kan[int(k[1:])], aktiv, ak, aufz=aufz, progr=progr)
      eltern = types.SimpleNamespace(commobject=co, kanaele=kan)
      for w in kan.values():
         w.alc7t = eltern
      return kan, [L.Geraetesicht("g1", 1, "A7", co, kan, True, True)]

   ERHALTUNG = (True, AKSTAT_AKKU_VOLL, False, PROG_LADEN)
   LAEUFT = (True, AKSTAT_AKKU_ANG, True, PROG_LADEN)

   def test_1_fertig_2_belegt(self):
      from pyalc7t import lotse as L, empfehlung as EMP
      kan, g = self.lage(k1=self.ERHALTUNG, k3=self.LAEUFT, k4=self.LAEUFT)
      self.assertIs(EMP.ladeteil_sperre(kan[2]), kan[1])
      self.assertIsNone(EMP.ladeteil_sperre(kan[1]), "Kanal 2 ist leer / channel 2 is empty")
      e = L.bewerten(self.a, "voll", g)
      x2 = next(x for x in e["alle"] if x["kanal"] == 2)
      self.assertFalse(x2["belegt"], "0.9.3.1: Rückfrage statt Warten / question instead of waiting")
      self.assertIn("Kanal 2 teilt sich eine Endstufe mit Kanal 1 (Erhaltungsladung) – sie wird vor dem Start beendet, "
                    "danach Akku aus Kanal 1 entnehmen", x2["hinweise"])
      self.assertEqual(e["vorschlag"]["kanal"], 1, "der fertige Kanal selbst / the finished channel itself")
      # fertig vor dem blockierten Partner / finished before the blocked partner
      reihe = [x["kanal"] for x in e["alle"]]
      self.assertLess(reihe.index(1), reihe.index(2))
      # Kanal 1 läuft richtig → 2 belegt mit „läuft gerade“; umgekehrt ebenso
      # channel 1 really runs → 2 busy with "running"; and the other way round
      kan, g = self.lage(k1=self.LAEUFT)
      x2 = next(x for x in L.bewerten(self.a, "voll", g)["alle"] if x["kanal"] == 2)
      self.assertTrue(x2["belegt"])
      self.assertIn("Kanal 2 teilt sich eine Endstufe mit Kanal 1, der gerade lädt – startet erst, wenn Kanal 1 "
                    "fertig ist", x2["hinweise"])
      kan, g = self.lage(k2=self.ERHALTUNG)
      x1 = next(x for x in L.bewerten(self.a, "voll", g)["alle"] if x["kanal"] == 1)
      self.assertFalse(x1["belegt"], "umgekehrt ebenso: Rückfrage statt Warten / likewise: question instead of waiting")
      self.assertTrue(any("Akku aus Kanal 2 entnehmen" in h for h in x1["hinweise"]), x1["hinweise"])
      # englisch / English
      from pyalc7t import api_texte as AT
      e = AT.lotse_en(L.bewerten(self.a, "voll", self.lage(k1=self.ERHALTUNG)[1]))
      x2 = next(x for x in e["alle"] if x["kanal"] == 2)
      self.assertIn("channel 2 shares one output stage with channel 1 (maintenance charge) – it is ended before the "
                    "start, then remove the battery from channel 1", [h.lower() for h in x2["hinweise"]])

   def test_freier_kanal_bleibt_erste_wahl(self):
      from pyalc7t import lotse as L
      kan, g = self.lage(k1=self.ERHALTUNG)
      e = L.bewerten(self.a, "voll", g)
      self.assertIn(e["vorschlag"]["kanal"], (3, 4), "ganz freier Kanal zuerst / completely free channel first")
      reihe = [x["kanal"] for x in e["alle"]]
      self.assertLess(reihe.index(3), reihe.index(1))
      self.assertLess(reihe.index(1), reihe.index(2))
      self.assertIn(1, [x["kanal"] for x in e["alternativen"]])
      self.assertIn(2, [x["kanal"] for x in e["alternativen"]], "0.9.3.1: mit Rückfrage / with question")

   def test_3_4_fertig_vor_gekuerztem_partner(self):
      from pyalc7t import lotse as L
      # Kanal 1 läuft (2 damit blockiert); Kanal 3 in Erhaltung mit 0,8 A → Kanal 4 bekäme nur 0,2 A
      # channel 1 runs (2 thus blocked); channel 3 in trickle charge with 0.8 A → channel 4 would get only 0.2 A
      kan, g = self.lage(k1=self.LAEUFT, k3=self.ERHALTUNG)
      kan[3].ILad = 0.8
      e = L.bewerten(self.a, "voll", g)
      reihe = [x["kanal"] for x in e["alle"]]
      self.assertLess(reihe.index(3), reihe.index(4), reihe)
      self.assertEqual(e["vorschlag"]["kanal"], 3)
      self.assertFalse(next(x for x in e["alle"] if x["kanal"] == 4)["belegt"], "3/4 laufen gleichzeitig")
      # bekommt Kanal 4 trotzdem den vollen Strom, bleibt er (ganz frei) erste Wahl
      # if channel 4 still gets the full current it stays first choice (completely free)
      kan[3].ILad = kan[3].IEntl = 0.05
      e = L.bewerten(self.a, "voll", g)
      self.assertEqual(e["vorschlag"]["kanal"], 4)

   def test_start_2_bei_aktivem_1_abgelehnt(self):
      from pyalc7t import lotse_quelle as LQ, httpdienst as H, zustand as Z
      # Mac-App 0.9.3.1 (Mathias 29.12.): Kanal 1 fertig → kein Ablehnen mehr, sondern beenden und starten wie in
      # Kachel und Fenster (tests/test_api0931.py). Hier nur noch der wirklich ladende Partner.
      # 0.9.3.1: channel 1 finished → no refusal any more but end and start (test_api0931.py); only the charging
      # partner here.
      for k1, erwartet, erwartet_en in (
            (self.LAEUFT, "Kanal 2 teilt sich eine Endstufe mit Kanal 1, der gerade lädt – startet erst, wenn Kanal 1 "
             "fertig ist", "shares one output stage with channel 1, which is charging right now"),):
         kan = {k: kanal(k, u=1.3) for k in (1, 2, 3, 4)}
         setze(kan[1], k1[0], k1[1], aufz=k1[2], progr=k1[3])
         g = geraet(kan)
         gestartet = []
         alt = LQ.programmieren_und_starten
         LQ.programmieren_und_starten = lambda *a, **k: gestartet.append(a) or True
         try:
            q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
            ok, text = q.starten("T0931", "voll", "g1", 2)
            self.assertFalse(ok)
            self.assertIn(erwartet, text)
            # Dialogweg: lädt Kanal 1, schlägt die Prüfung mit demselben Text fehl; ist er fertig, besteht sie (das
            # Fenster fragt dann vor dem Start). / dialog path: if channel 1 charges the check fails with the same
            # text; if it has finished the check passes (the window asks before the start).
            x, fehler, _abw = LQ.plan_pruefen("T0931", "voll", "g1", 2, LQ.L.aus_app(types.SimpleNamespace(geraete=[g])))
            if k1 is self.LAEUFT:
               self.assertIsNone(x)
               self.assertIn(erwartet, fehler)
            else:
               self.assertIsNotNone(x, fehler)
            z = Z.Zustand(); z.setzen([], {})
            srv = H.Server(z, dict(port=0, token=TOKEN, steuern=True, webseite=False, drucken=False))
            srv.starten(); self.addCleanup(srv.stoppen)
            z.lotse = q
            for sprache, wort in (("", erwartet), ("?lang=en", erwartet_en)):
               r = urllib.request.Request("http://127.0.0.1:%d/api/v1/lotse/start%s" % (srv.port(), sprache),
                                          data=json.dumps(dict(akku="T0931", zweck="voll", geraet="g1", kanal=2,
                                                               bestaetigt=True)).encode(), method="POST")
               r.add_header("Authorization", "Bearer " + TOKEN)
               try:
                  with urllib.request.urlopen(r, timeout=10) as a:
                     code, d = a.status, json.loads(a.read())
               except urllib.error.HTTPError as x_:
                  code, d = x_.code, json.loads(x_.read() or b"{}")
               self.assertEqual(code, 409, d)
               self.assertEqual(set(d), {"ok", "meldung"})
               self.assertIn(wort.lower(), d["meldung"].lower())
            self.assertEqual(gestartet, [])
         finally:
            LQ.programmieren_und_starten = alt

   def test_schnellstart_empfehlung(self):
      from pyalc7t import empfehlung as EMP
      kan = {k: kanal(k, u=1.3) for k in (1, 2, 3, 4)}
      setze(kan[1], *self.ERHALTUNG[:2], aufz=False, progr=PROG_LADEN)
      setze(kan[3], *self.LAEUFT[:2], aufz=True)
      setze(kan[4], *self.LAEUFT[:2], aufz=True)
      g = geraet(kan)
      self.assertIsNone(EMP.bester_kanal(self.a, g), "1 fertig (Schnellstart: erst beenden), 2 blockiert")
      self.assertIn("K2 belegt", EMP.uebersicht(self.a, g))
      setze(kan[1], False, AKSTAT_KEIN_AKKU)
      self.assertEqual(EMP.bester_kanal(self.a, g), 1)
      self.assertNotIn("K2 belegt", EMP.uebersicht(self.a, g))

   def test_kopplung_aus_geraetebeschreibung(self):
      """DE: 0.9.3.1 (Punkt 5): gekoppelt wird über die Gerätebeschreibung (endstufen_paare), nicht als Sonderfall.
      EN: 0.9.3.1 (item 5): coupling comes from the device description (endstufen_paare), not a special case."""
      from pyalc7t import empfehlung as EMP
      # ALM 7010/9010-artig mit Endstufenpaar 1/2 (nacheinander): jetzt ebenfalls gekoppelt (vorsichtig)
      # ALM-like with output stage pair 1/2 (one after the other): now coupled as well (cautious)
      co = types.SimpleNamespace(endstufen_paar=lambda k: {1: 2, 2: 1}.get(k))
      kan = {1: kanal(1, co, aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True), 2: kanal(2, co)}
      for w in kan.values():
         w.alc7t = types.SimpleNamespace(commobject=co, kanaele=kan)
      self.assertIs(EMP.ladeteil_sperre(kan[2]), kan[1])
      self.assertEqual(EMP.ladeteil_lage(kan[2])[1], "laeuft")
      self.assertIsNone(EMP.bester_kanal(self.a, kan[2].alc7t))
      # ohne Endstufenpaar (ALC 8500, MC3000): keine Kopplung / without a pair: no coupling
      co2 = types.SimpleNamespace(endstufen_paar=lambda k: None)
      kan2 = {1: kanal(1, co2, aktiv=True, ak=AKSTAT_AKKU_ANG, aufz=True), 2: kanal(2, co2)}
      for w in kan2.values():
         w.alc7t = types.SimpleNamespace(commobject=co2, kanaele=kan2)
      self.assertIsNone(EMP.ladeteil_sperre(kan2[2]))
      self.assertEqual(EMP.bester_kanal(self.a, kan2[2].alc7t), 2)
      # ALC 7000: Kanal 3/4 sind kein Endstufenpaar / channels 3/4 are no output stage pair
      self.assertIsNone(alc7000().endstufen_paar(3))
      self.assertEqual((alc7000().endstufen_paar(1), alc7000().endstufen_paar(2)), (2, 1))


if __name__ == "__main__":
   unittest.main()
