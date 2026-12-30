# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1: Fehler und Entscheidungen nach Mathias' Gerätetest (28./29.12.2026):
#   A1. lotse/start über die Schnittstelle beendet einen FERTIGEN Endstufen-Partner selbst (wie Kachel und Fenster),
#       startet den Kanal und meldet „Akku aus Kanal Y entnehmen“ (Programmfenster und Dienst).
#   A2. Kachel und Schnittstelle zeigen in der Anfangsphase (aktiv, Laden, 0 A) denselben Zustand (zustand.kanal_code).
#   A3. Kachel zeigt beim wartenden Plan den Kein-Akku-/Tiefentlade-Hinweis mit Auffrischen-Alternative.
#   B2. Autostart eines wartenden Plans auch im Dienst ohne Bildschirm (gleiche Bedingungen, auto_lage).
#   B3. Gerät zählt nicht (ALC 7000 beim Auffrischen) → App zählt den Strom selbst (zustand.Ladezaehler).
#   B4. Schnittstellen-Start prüft Plan-Konflikte (409, code "plan_konflikt", Bestätigung plan_konflikt_bestaetigt).
#   B5. Auffrischen-Alternativen nennen einen fertigen Kanal „fertig“ statt „frei“.
# Nur künstliche Kanäle mit echtem ALC-7000-Treiber ohne geöffnete Schnittstelle; eigenes HOME (Scratch).
# 0.9.3.1: fixes and decisions after the device test (see above). Artificial channels with the real driver, port never
# opened; own HOME (scratch).
import json, os, sys, types, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-api0931-abcdef"


class K(types.SimpleNamespace):
   """Künstlicher Kanal; unbekannte Felder sind None. / artificial channel; unknown fields are None."""
   def __getattr__(self, n):
      if n.startswith("__"):
         raise AttributeError(n)
      return None


def kanal(nr, u=1.3):
   return K(kanalnummer=nr, KanStatus=KSTAT_INAKTIV, AkStatus=AKSTAT_KEIN_AKKU, Aufz=False, Progr=PROG_LADEN,
            UMess=u, IMess=0.0, IRichtg=STRR_UNDEF, ILad=0.1, IEntl=0.1, AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.0,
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


def geraet(kan, nr=1, name="A7"):
   from pyalc7t import treiber
   co = treiber.Alc7000Treiber("kein-port-api0931")
   g = types.SimpleNamespace(nr=nr, name=name, status=STAT_ENABLED, commthread=object(), treibertest=None,
                             commobject=co, kanaele=kan, modell="alc7000", port="kein-port-api0931")
   for w in kan.values():
      w.alc7t = g
   return g


def akku_anlegen(nr, cnenn, name, typ=AKKU_TYP_NIMH):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, 1, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


def plaene_setzen(liste):
   from pyalc7t import lotse as L
   with L._LOCK:
      d = L._lesen()
      d["plaene"] = [dict(x) for x in liste]
      L._schreiben(d)


PLAN64 = dict(nummer="A64", zweck="erstaufnahme", schritte=["erstaufnahme"], schritt=0, gid="g1", kanal=1,
              zustand="wartet", start="2026-12-28T11:32:35", benutzer="")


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
      for nr in ("A63", "A64", "A65"):
         akku_anlegen(nr, 2.6, "NiMH AA 2600 (A0931)")

   def setUp(self):
      plaene_setzen([])
      from pyalc7t import lotse as L
      L._AUTO_VERSUCH.clear()
      self.meld = []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: self.meld.append(str(text))
      self.addCleanup(setattr, L, "melden", alt)

   def programm_patchen(self):
      """programmieren_und_starten durch eine Aufzeichnung ersetzen. / replace by a recorder."""
      from pyalc7t import lotse_quelle as LQ
      ablauf = []
      alt = LQ.programmieren_und_starten

      def starten(k, a, prog, ilad, ientl, fertig, *x):
         ablauf.append(("start", k.kanalnummer))
         fertig(True, "gestartet")
         return True
      LQ.programmieren_und_starten = starten
      self.addCleanup(setattr, LQ, "programmieren_und_starten", alt)
      return ablauf

   def lage_partner_fertig(self):
      """K2 fertig (Entl./Laden voll, Erhaltung) mit Akku A63, K1 frei mit Akku drin. / K2 finished, K1 free."""
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kan[2].akku_nr = "A63"
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      g = geraet(kan)
      return kan, g

   def server(self, quelle, steuern=True):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=steuern, webseite=False, drucken=False))
      srv.starten(); self.addCleanup(srv.stoppen)
      z.lotse = quelle
      return srv

   def post(self, srv, pfad, daten, sprache=""):
      r = urllib.request.Request("http://127.0.0.1:%d/api/v1/%s%s" % (srv.port(), pfad, sprache),
                                 data=json.dumps(daten).encode(), method="POST")
      r.add_header("Authorization", "Bearer " + TOKEN)
      try:
         with urllib.request.urlopen(r, timeout=15) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")


# ------------------------------------------------------------------------------------- A1: Partner über die API
class ApiPartnerFertig(Basis):

   def test_app_beendet_partner_und_startet(self):
      from pyalc7t import lotse_quelle as LQ, lotse as L
      kan, g = self.lage_partner_fertig()
      ablauf = self.programm_patchen()

      def stop(cb=None):
         ablauf.append("stop2"); kan[2].KanStatus = KSTAT_INAKTIV
         if cb:
            cb(True)
         return True
      kan[2].do_stop = stop
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      srv = self.server(q)
      code, d = self.post(srv, "lotse/start", dict(akku="A64", zweck="voll", geraet="g1", kanal=1, bestaetigt=True))
      self.assertEqual(code, 200, d)
      self.assertTrue(d["ok"])
      self.assertEqual(ablauf, ["stop2", ("start", 1)])
      self.assertEqual(d["partner_beendet"], "A7 · Kanal 2")
      self.assertIn("Akku A63 aus A7 · Kanal 2 entnehmen", d["entnehmen"])
      self.assertIn("A7 · Kanal 2 ist fertig und wird beendet", d["meldung"])
      self.assertTrue(any("Akku A63 aus A7 · Kanal 2 entnehmen – er wird nicht mehr geladen" in m for m in self.meld),
                      self.meld)
      self.assertTrue(any(p["nummer"] == "A64" and p["zustand"] == "laeuft" for p in L.plaene()))

   def test_app_englisch(self):
      from pyalc7t import lotse_quelle as LQ
      kan, g = self.lage_partner_fertig()
      self.programm_patchen()
      kan[2].do_stop = lambda cb=None: (setattr(kan[2], "KanStatus", KSTAT_INAKTIV), cb and cb(True), True)[2]
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      srv = self.server(q)
      code, d = self.post(srv, "lotse/start", dict(akku="A64", zweck="voll", geraet="g1", kanal=1, bestaetigt=True),
                          "?lang=en")
      self.assertEqual(code, 200, d)
      self.assertIn("has finished and is ended", d["meldung"])
      self.assertIn("Remove battery A63 from", d["entnehmen"])

   def test_app_partner_laeuft_weiter_abgelehnt(self):
      from pyalc7t import lotse_quelle as LQ
      kan, g = self.lage_partner_fertig()
      setze(kan[2], **LAEUFT)
      ablauf = self.programm_patchen()
      kan[2].do_stop = lambda cb=None: ablauf.append("stop2") or True
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      ok, text = q.starten("A64", "voll", "g1", 1)
      self.assertFalse(ok)
      self.assertIn("der gerade lädt", text)
      self.assertEqual(ablauf, [], "nie unterbrechen / never interrupt")

   def test_app_stop_fehlgeschlagen(self):
      from pyalc7t import lotse_quelle as LQ
      kan, g = self.lage_partner_fertig()
      ablauf = self.programm_patchen()
      kan[2].do_stop = lambda cb=None: (cb and cb(False), True)[1]
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      erg = q.starten("A64", "voll", "g1", 1)
      self.assertTrue(erg[0], "Antwort kommt vor dem Ende des Stopps / answer comes before the stop ends")
      self.assertEqual(ablauf, [], "ohne beendeten Partner kein Start / no start without ended partner")
      self.assertTrue(any("konnte nicht beendet werden" in m for m in self.meld), self.meld)

   def dienst(self, kan):
      """Künstlicher Dienst mit einem Gerätefaden. / artificial service with one device thread."""
      from pyalc7t import lotse_quelle as LQ, zustand as Z, treiber
      co = treiber.Alc7000Treiber("kein-port-api0931d")
      eltern = types.SimpleNamespace(kanaele=kan, commobject=co)
      for w in kan.values():
         w.alc7t = eltern
      befehle = []

      def befehl(k, aktion, frist=10):
         befehle.append((k, aktion))
         if aktion == "stopp":
            kan[k].KanStatus = KSTAT_INAKTIV
         return True, "%s gesendet" % aktion
      f = types.SimpleNamespace(gid="g1", nr=1, co=co, kanaele=kan, verbunden=True, befehl=befehl,
                                eintrag=dict(name="A7", modell="alc7000", port="x"))
      dienst = types.SimpleNamespace(faeden=[f])
      z = Z.Zustand()
      z.befehl = lambda gid, k, a: befehl(k, a)
      dienst.zustand = z
      q = LQ.DienstQuelle(dienst)
      z.lotse = q
      # Abbild für zustand.ausfuehren / snapshot for zustand.ausfuehren
      z.setzen([dict(id="g1", name="A7", schreiben_freigegeben=True, verbunden=True,
                     kanaele=[dict(nr=n) for n in kan])], {})
      # Gerät „passend eingestellt“ / device "set right"
      alt = LQ.L.dienst_start_pruefen
      LQ.L.dienst_start_pruefen = lambda *a: ""
      self.addCleanup(setattr, LQ.L, "dienst_start_pruefen", alt)
      return q, befehle

   def test_dienst_beendet_partner_und_startet(self):
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kan[2].akku_nr = "A63"
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = self.dienst(kan)
      erg = q.starten("A64", "voll", "g1", 1)
      self.assertTrue(erg[0], erg)
      self.assertEqual(befehle, [(2, "stopp"), (1, "start")])
      self.assertEqual(erg[2]["partner_beendet"], "A7 · Kanal 2")
      self.assertTrue(any("Akku A63 aus A7 · Kanal 2 entnehmen" in m for m in self.meld), self.meld)

   def test_dienst_ohne_passende_einstellung_partner_bleibt(self):
      from pyalc7t import lotse_quelle as LQ
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = self.dienst(kan)
      LQ.L.dienst_start_pruefen = lambda *a: "Am Gerät einstellen: Programm Laden"
      ok, text = q.starten("A64", "voll", "g1", 1)[:2]
      self.assertFalse(ok)
      self.assertEqual(befehle, [], "Partner nicht umsonst beenden / do not end the partner in vain")


# ------------------------------------------------------------------------------------- A2: ein Zustand
class EinZustand(Basis):

   def test_anfangsphase_laden_ohne_strom(self):
      """Gerätetest 28.12. 22:37: Auffrischen ab 0 V – aktiv, Laden, 0,000 A: Kachel „lädt“, API sagte 4."""
      from pyalc7t import zustand as Z, kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      w = kan[1]
      setze(w, True, AKSTAT_AKKU_ANG, aufz=True, progr=PROG_REFRESH, i=0.0)
      w.IRichtg, w.UMess = STRR_LADEN, 0.113
      kd = Z.kanal_aus_werten(1, True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, PROG_REFRESH, 0, 1, 2.6, 0.113, 0.0,
                              0.0)
      Z.vorgang_fertig_setzen(kd, w, True)
      self.assertEqual(kd["statuscode"], 2)
      self.assertEqual(Z.kanal_code(w, True), kd["statuscode"])
      t = kachel.Kachel(w)
      t._refresh()
      self.assertEqual(t.zustand.text(), Z.STATUSCODES[kd["statuscode"]])
      # entladen ohne Strom ebenso / discharging without current likewise
      w.IRichtg = STRR_ENTLADEN
      self.assertEqual(Z.kanal_code(w, True), 3)
      t._refresh()
      self.assertEqual(t.zustand.text(), "entlädt")

   def test_erhaltung_und_ohne_richtung(self):
      from pyalc7t import zustand as Z
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kan[2].IRichtg = STRR_LADEN
      self.assertEqual(Z.kanal_code(kan[2], True), 4, "fertig = Erhaltung / finished = trickle")
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_UNDEF, 0.0), 4)
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_UNDEF, 0.2), 2)

   def test_pause_vom_treiber(self):
      """ALC 8xxx: Ladestufe „Pause/Warten“ → Kachel und Schnittstelle 4."""
      from pyalc7t import zustand as Z, kachel, treiber_alc8xxx as T8
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      co = types.SimpleNamespace(_stufe={1: 0x20}, stufe_pause=lambda k: T8.stufe_art(co._stufe.get(k)) == "pause")
      g.commobject = co
      w = kan[1]
      setze(w, True, AKSTAT_AKKU_ANG, aufz=True, i=0.0)
      w.IRichtg = STRR_LADEN
      self.assertEqual(Z.kanal_code(w, True), 4)
      kd = Z.kanal_aus_werten(1, True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, PROG_LADEN, 0, 1, 2.6, 1.2, 0.0, 0.1)
      Z.vorgang_fertig_setzen(kd, w, True)
      self.assertEqual((kd["statuscode"], kd["vorgang_fertig"]), (4, False))
      t = kachel.Kachel(w)
      t._refresh()
      self.assertEqual(t.zustand.text(), "Pause")
      co._stufe[1] = 0x40                                  # Laden / charging
      self.assertEqual(Z.kanal_code(w, True), 2)


# ------------------------------------------------------------------------------------- A3: Kachel-Hinweis
class KachelHinweis(Basis):

   def kachel_mit_plan(self, **plan):
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      kan[1].UMess = 0.0
      plaene_setzen([dict(PLAN64, **plan)])
      t = kachel.Kachel(kan[1])
      t._refresh()
      return kan, t

   def test_kein_akku_hinweis_mit_alternative(self):
      from pyalc7t import lotse as L
      text = L.TIEF_TEXT["auffrischen"] % ("A64", "Erstaufnahme")
      kan, t = self.kachel_mit_plan(spannung_hinweis=text, vorschlag_zweck="auffrischen",
                                    auffrischen_alternative="Besser Auffrischen – geht auf A7 · Kanal 1 (hier).")
      h = t.warnung.text()
      self.assertIn("Ladelotse: Akku A64 (Erstaufnahme) ist für diesen Kanal vorgesehen", h)
      self.assertIn("Kein Akku erkannt – oder Akku A64 ist tiefentladen", h)
      self.assertIn("Besser Auffrischen – geht auf A7 · Kanal 1 (hier).", h)
      self.assertIn("href='plan_auffrischen'", h)
      self.assertIn("Kein Akku erkannt", t.warnung.toolTip())
      # Klick stellt den Plan um / click switches the plan
      t._warnung_link("plan_auffrischen")
      p = L.plaene()[0]
      self.assertEqual(p["zweck"], "auffrischen")
      self.assertNotIn("spannung_hinweis", p)
      self.assertNotIn("Kein Akku erkannt", t.warnung.text())

   def test_einlegen(self):
      kan, t = self.kachel_mit_plan(spannung_hinweis="einlegen")
      self.assertIn("Akku A64 in Kanal 1 einlegen", t.warnung.text())

   def test_ohne_hinweis_wie_bisher(self):
      kan, t = self.kachel_mit_plan()
      self.assertNotIn("<br>", t.warnung.text())
      self.assertIn("vorgesehen", t.warnung.text())


# ------------------------------------------------------------------------------------- B2: Autostart im Dienst
class DienstAutostart(Basis):

   def test_beobachten_startet_im_dienst(self):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kan[2].akku_nr = "A63"
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = ApiPartnerFertig.dienst(self, kan)
      plaene_setzen([PLAN64])
      bild = {"geraete": [{"id": "g1", "verbunden": True, "kanaele": [
         dict(nr=1, statuscode=1, laeuft=False, fertig=False, vorgang_fertig=False, akku="", spannung_v=1.3),
         dict(nr=2, statuscode=4, laeuft=True, fertig=False, vorgang_fertig=True, akku="A63", spannung_v=1.4),
         dict(nr=3, statuscode=1, laeuft=False), dict(nr=4, statuscode=1, laeuft=False)]}]}
      L.beobachten(bild, q.geraete, q.auto_starten)
      self.assertEqual(befehle, [(2, "stopp"), (1, "start")])
      self.assertTrue(any("Akku A63 aus A7 · Kanal 2 entnehmen" in m for m in self.meld), self.meld)
      self.assertEqual(L.plaene()[0]["zustand"], "laeuft")

   def test_einstellung_paßt_nicht_einmal_melden(self):
      from pyalc7t import lotse_quelle as LQ
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = ApiPartnerFertig.dienst(self, kan)
      LQ.L.dienst_start_pruefen = lambda *a: "Programm Laden einstellen"
      LQ._AUTO_GEMELDET.clear()
      self.assertFalse(q.auto_starten("A64", "voll", "g1", 1))
      self.assertFalse(q.auto_starten("A64", "voll", "g1", 1))
      self.assertEqual(befehle, [])
      self.assertEqual(sum("startet aber nicht von selbst" in m for m in self.meld), 1, self.meld)

   def test_partner_arbeitet_kein_autostart(self):
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], **LAEUFT)
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = ApiPartnerFertig.dienst(self, kan)
      self.assertFalse(q.auto_starten("A64", "voll", "g1", 1))
      self.assertEqual(befehle, [])

   def test_dienst_haengt_starter_ein(self):
      import inspect
      from pyalc7t import dienst
      self.assertIn("auto_starten", inspect.getsource(dienst.Dienst.__init__))


# ------------------------------------------------------------------------------------- B3: eigener Zähler
class Zaehler(unittest.TestCase):

   def test_geraet_zaehlt_nicht(self):
      """K4 28.12.: Gerätezähler bleibt beim Laden auf 0,54 Ah stehen."""
      from pyalc7t import zustand as Z
      z = Z.Ladezaehler()
      t = 1000.0
      self.assertAlmostEqual(z.wert(True, STRR_LADEN, 0.54, 0.5, jetzt=t), 0.0)
      for _ in range(36):                          # 36 × 100 s bei 0,5 A = 0,5 Ah × 0,975
         t += 100
         c = z.wert(True, STRR_LADEN, 0.54, 0.5, jetzt=t)
      self.assertAlmostEqual(c, 0.5 * 0.975, places=3)
      self.assertTrue(z.selbst_gezaehlt)
      # Lücke über 120 s zählt nur 120 s / gap over 120 s counts only 120 s
      c2 = z.wert(True, STRR_LADEN, 0.54, 0.5, jetzt=t + 3600)
      self.assertAlmostEqual(c2 - c, 0.5 * 120 / 3600 * 0.975, places=4)

   def test_geraet_zaehlt(self):
      from pyalc7t import zustand as Z
      z = Z.Ladezaehler()
      z.wert(True, STRR_ENTLADEN, 0.0, 0.5, jetzt=0)
      z.wert(True, STRR_ENTLADEN, 0.0, 0.5, jetzt=60)
      self.assertAlmostEqual(z.wert(True, STRR_ENTLADEN, 0.02, 0.5, jetzt=120), 0.02)
      self.assertFalse(z.selbst_gezaehlt)
      # neue Phase (Laden), Gerät setzt zurück und zählt dann / new phase, device resets and then counts
      self.assertAlmostEqual(z.wert(True, STRR_LADEN, 0.02, 0.5, jetzt=130), 0.0)
      z.wert(True, STRR_LADEN, 0.0, 0.5, jetzt=140)
      self.assertAlmostEqual(z.wert(True, STRR_LADEN, 0.03, 0.5, jetzt=300), 0.03)
      # kein Vorgang → Gerätewert / no run → device value
      self.assertAlmostEqual(z.wert(False, STRR_LADEN, 0.03, 0.0), 0.03)

   def test_eigener_wert_vom_programmfenster(self):
      from pyalc7t import zustand as Z
      z = Z.Ladezaehler()
      self.assertAlmostEqual(z.wert(True, STRR_LADEN, 0.0, 0.26, eigen_ah=0.93), 0.93)

   def test_aus_app_meldet_eigenen_zaehler(self):
      from pyalc7t import zustand as Z
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      w = kan[1]
      setze(w, True, AKSTAT_AKKU_ANG, aufz=True, progr=PROG_REFRESH, i=0.262)
      w.IRichtg, w.CMess, w.CLad = STRR_LADEN, 0.0, 0.93
      alc = types.SimpleNamespace(geraete=[g])
      geraete, _kurven = Z.aus_app(alc, mit_kurven=False)
      k1 = next(k for k in geraete[0]["kanaele"] if k["nr"] == 1)
      self.assertAlmostEqual(k1["kapazitaet_mah"], 930.0, places=0)

   def test_dienst_rechnet_selbst(self):
      import inspect
      from pyalc7t import dienst
      self.assertIn("zaehler_von(w)", inspect.getsource(dienst.Geraetefaden._kanal_lesen))


# ------------------------------------------------------------------------------------- B4: Plan-Konflikt
class PlanKonflikt(Basis):

   def test_api_fragt_und_startet_nach_bestaetigung(self):
      from pyalc7t import lotse_quelle as LQ, lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[3], False, AKSTAT_AKKU_ANG)
      g = geraet(kan)
      ablauf = self.programm_patchen()
      plaene_setzen([dict(PLAN64, kanal=3)])
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      srv = self.server(q)
      auftrag = dict(akku="A65", zweck="voll", geraet="g1", kanal=3, bestaetigt=True)
      code, d = self.post(srv, "lotse/start", auftrag)
      self.assertEqual(code, 409, d)
      self.assertFalse(d["ok"])
      self.assertEqual(d["code"], "plan_konflikt")
      self.assertIn("Plan Akku A64 (Erstaufnahme) wollte", d["rueckfrage"])
      self.assertIn("Trotzdem starten?", d["rueckfrage"])
      self.assertIn("Nicht gestartet", d["meldung"])
      self.assertEqual(d["konflikte"][0]["akku"], "A64")
      self.assertEqual(d["konflikte"][0]["kanal"], 3)
      self.assertEqual(ablauf, [])
      # englisch / English
      code, d = self.post(srv, "lotse/start", auftrag, "?lang=en")
      self.assertEqual(code, 409)
      self.assertIn("Start anyway?", d["rueckfrage"])
      self.assertIn("Not started", d["meldung"])
      # bestätigt → Start / confirmed → start
      code, d = self.post(srv, "lotse/start", dict(auftrag, plan_konflikt_bestaetigt=True))
      self.assertEqual(code, 200, d)
      self.assertEqual(set(d), {"ok", "meldung"}, "ohne Konflikt nur die bisherigen Felder / old fields only")
      self.assertEqual(ablauf, [("start", 3)])

   def test_eigener_plan_kein_konflikt(self):
      from pyalc7t import lotse_quelle as LQ
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[3], False, AKSTAT_AKKU_ANG)
      g = geraet(kan)
      ablauf = self.programm_patchen()
      plaene_setzen([dict(PLAN64, kanal=3)])
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      ok, text = q.starten("A64", "erstaufnahme", "g1", 3)[:2]
      self.assertTrue(ok, text)
      self.assertEqual(ablauf, [("start", 3)])

   def test_partnerkanal_im_dienst(self):
      """Plan wartet auf Kanal 2 – Start auf Kanal 1 (Endstufen-Partner) im Dienst → Konflikt."""
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      q, befehle = ApiPartnerFertig.dienst(self, kan)
      plaene_setzen([dict(PLAN64, kanal=2)])
      erg = q.starten("A65", "voll", "g1", 1)
      self.assertFalse(erg[0])
      self.assertEqual(erg[2]["code"], "plan_konflikt")
      self.assertEqual(befehle, [])
      erg = q.starten("A65", "voll", "g1", 1, plan_konflikt_ok=True)
      self.assertTrue(erg[0], erg)
      self.assertEqual(befehle, [(1, "start")])

   def test_webseite_fragt_nach(self):
      from pyalc7t import webseiten
      import inspect
      quelle = inspect.getsource(webseiten)
      self.assertIn('x.daten.code === "plan_konflikt"', quelle)
      self.assertIn("plan_konflikt_bestaetigt: true", quelle)


# ------------------------------------------------------------------------------------- B5: „fertig“ statt „frei“
class AlternativeFertig(Basis):

   def test_fertiger_kanal_heisst_fertig(self):
      from pyalc7t import lotse as L, akkudb, texte as T
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[3], True, AKSTAT_AKKU_VOLL, progr=PROG_LADEN, i=0.03)     # Kanal 3 in Erhaltung / trickle
      g = geraet(kan)
      sicht = L.aus_app(types.SimpleNamespace(geraete=[g]))
      a = akkudb.akku("A64")
      text = L.auffrischen_alternativen(a, sicht, "g1", 1)
      self.assertIn("Kanal 3 (fertig)", text)
      self.assertNotIn("Kanal 3 (frei)", text)
      self.assertIn("(finished)", T.uebersetzen(text, "en"))


if __name__ == "__main__":
   unittest.main()
