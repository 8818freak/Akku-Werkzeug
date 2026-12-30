# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1: Befunde aus Mathias' Gerätetest am echten ALC 7000 (FW V1.6) vom 28.12.2026:
#   1. Entnahmehinweis blieb hängen – das Gerät hält „voll“ nach dem Ende fest, die Spannung fällt aber auf 0 →
#      Entnahme über die Spannung erkennen, neue Zuordnung = neuer Akku, Hinweis per Klick quittierbar, Lotse-Plan
#      für einen anderen Akku verdrängt ihn.
#   2. Falsche Herkunft „am Gerät gestartet“, wenn die App ohne vorheriges Programmieren startet (z. B. nach dem
#      Beenden des Endstufen-Partners) → do_start setzt von_app.
#   3. Wartende Pläne, die den Kanal bzw. seinen Endstufen-Partner vorgesehen haben → Rückfrage bei jedem Start;
#      Pläne mit belegtem Zielkanal werden neu bewertet.
#   4. Gleichwertige Kanäle (gemeinsame Endstufe/Stromgrenze): Kanal, in dem der Akku steckt, sonst der fertige;
#      Vorschlag nennt beide und den Entnahmehinweis.
#   5. Lotse: belegter bester Kanal → vorgesehene Ströme statt 0,000.
# Nur künstliche Kanäle mit echten Treibern ohne geöffnete Schnittstelle; eigenes HOME (Scratch).
# 0.9.3.1: findings of Mathias' device test on the real ALC 7000 (see above, items 1–5). Artificial channels with
# real drivers, port never opened; own HOME (scratch).
import os, sys, types, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *


class K(types.SimpleNamespace):
   """Künstlicher Kanal; unbekannte Felder sind None. / artificial channel; unknown fields are None."""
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


def geraet(kan, nr=1, name="A7"):
   from pyalc7t import treiber
   co = treiber.Alc7000Treiber("kein-port-0931g")
   g = types.SimpleNamespace(nr=nr, name=name, status=STAT_ENABLED, commthread=object(), treibertest=None,
                             commobject=co, kanaele=kan, modell="alc7000", port="kein-port-0931g")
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


def plaene_setzen(liste):
   from pyalc7t import lotse as L
   with L._LOCK:
      d = L._lesen()
      d["plaene"] = [dict(x) for x in liste]
      L._schreiben(d)


PLAN62 = dict(nummer="G62", zweck="pflege", schritte=["pflege:0", "pflege:1"], schritt=1, gid="g1", kanal=4,
              zustand="naechster", benutzer="", start="2026-12-28T05:45:54", ziel_gid="g1", ziel_kanal=1, ziel_schritt=1)
PLAN64 = dict(nummer="G64", zweck="erstaufnahme", schritte=["erstaufnahme"], schritt=0, gid="g1", kanal=1,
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
      cls.a = akku_anlegen("G63", 2.6, "NiMH AA 2600 (G0931)")
      akku_anlegen("G62", 2.6, "NiMH AA 2600 (G0931)")
      akku_anlegen("G64", 2.6, "NiMH AA 2600 (G0931)")

   def setUp(self):
      plaene_setzen([])
      from pyalc7t import lotse as L
      L._ZIEL_SIG.clear()

   def frage_patchen(self, antwort):
      from PySide6 import QtWidgets
      fragen = []
      alt = QtWidgets.QMessageBox.question
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2]), antwort)[1])
      self.addCleanup(setattr, QtWidgets.QMessageBox, "question", alt)
      return fragen


# ------------------------------------------------------------------------------------- Punkt 1: Entnahme
class Entnahme(Basis):

   def kanalobjekt(self, **werte):
      """Kanal mit den echten Methoden aus cls_kanal (ohne Qt-Objekt). / channel with the real methods."""
      from pyalc7t import alckanal as AK
      f = K(kanalnummer=1, KanStatus=KSTAT_INAKTIV, AkStatus=AKSTAT_AKKU_VOLL, UMess=1.391, Aufz=False,
            akku_anzeige="60", Beschreibung="Akku 60", _zuordnung_bereit=True, _akku_nr="")
      f.__dict__.update(werte)
      f._le_schluessel = lambda: "g1/k1"
      f._zuordnung_sichern = lambda: None
      f.neuer_akku = lambda: AK.cls_kanal.neuer_akku(f)
      return f, AK

   def test_spannung_null_heisst_entnommen(self):
      """Rohdaten 28.12.: K1 „voll“ (s=2) bleibt, Spannung 1,391 V → 0 V → 0,126 V (Akku 64 eingelegt)."""
      from pyalc7t import letztes_ergebnis as LE
      f, AK = self.kanalobjekt()
      LE.merken("g1/k1", "Akku voll", "60")
      AK.cls_kanal._entnahme_pruefen(f)
      self.assertEqual(f.AkStatus, AKSTAT_AKKU_VOLL, "Akku 60 steckt noch / still inserted")
      self.assertFalse(f._entnommen)
      f.UMess, f.AkStatus = 0.0, AKSTAT_AKKU_VOLL                       # entnommen, Gerät meldet weiter „voll“
      AK.cls_kanal._entnahme_pruefen(f)
      self.assertEqual(f.AkStatus, AKSTAT_KEIN_AKKU)
      self.assertEqual(f.akku_anzeige, "", "nur angezeigter Akku 60 vergessen / shown battery forgotten")
      self.assertIsNone(LE.holen("g1/k1"))
      f.UMess, f.AkStatus = 0.126, AKSTAT_AKKU_VOLL                     # Akku 64 (tiefentladen) eingelegt
      AK.cls_kanal._entnahme_pruefen(f)
      self.assertEqual(f.AkStatus, AKSTAT_AKKU_ANG, "neuer Akku: bereit statt voll / new battery: ready")
      f.KanStatus = KSTAT_AKTIV                                         # neuer Lauf setzt zurück / new run resets
      AK.cls_kanal._entnahme_pruefen(f)
      self.assertFalse(f._entnommen)

   def test_zugeordneter_akku_bleibt(self):
      f, AK = self.kanalobjekt(_akku_nr="64")
      f.akku_nr = "64"
      f.UMess = 0.0
      AK.cls_kanal._entnahme_pruefen(f)
      self.assertEqual(f.akku_anzeige, "60", "nur ohne Zuordnung vergessen / only forgotten without assignment")

   def test_neue_zuordnung_ist_neuer_akku(self):
      """Befund: Akku 64 von Hand zugeordnet, Kachel blieb „voll“ mit Entnahmehinweis."""
      from pyalc7t import letztes_ergebnis as LE
      f, AK = self.kanalobjekt(UMess=0.126)
      LE.merken("g1/k1", "Akku voll", "60")
      AK.cls_kanal.akku_nr.fset(f, "64")
      self.assertTrue(f._entnommen)
      self.assertEqual(f.AkStatus, AKSTAT_AKKU_ANG)
      self.assertIsNone(LE.holen("g1/k1"))
      # laufender Kanal: Zuordnung ändert den Zustand nicht / running channel: no change
      f, AK = self.kanalobjekt(KanStatus=KSTAT_AKTIV)
      AK.cls_kanal.akku_nr.fset(f, "64")
      self.assertEqual(f.AkStatus, AKSTAT_AKKU_VOLL)
      # Ende eines Vorgangs leert die Zuordnung – kein „neuer Akku“ / end of a run clears it – no "new battery"
      f, AK = self.kanalobjekt(_akku_nr="60")
      AK.cls_kanal.akku_nr.fset(f, "")
      self.assertEqual(f.AkStatus, AKSTAT_AKKU_VOLL)

   def kachel(self):
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      kan[1].akku_anzeige = "60"
      t = kachel.Kachel(kan[1])
      setze(kan[1], **ERHALTUNG); t._refresh()
      setze(kan[1], False, AKSTAT_AKKU_VOLL); t._refresh()
      self.assertIn("Akku aus Kanal 1 entnehmen", t.warnung.text())
      return kan, t

   def test_kachel_entnommen(self):
      kan, t = self.kachel()
      kan[1]._entnommen = True
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text())

   def test_kachel_anderer_akku(self):
      kan, t = self.kachel()
      kan[1].akku_nr = "64"
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text(), "Hinweis gehört zu Akku 60 / note belongs to battery 60")

   def test_kachel_quittieren(self):
      kan, t = self.kachel()
      self.assertIn("href='entnahme_ok'", t.warnung.text())
      gerufen = []
      kan[1].neuer_akku = lambda: (gerufen.append(1), setattr(kan[1], "_entnommen", True))
      t._warnung_link("entnahme_ok")
      self.assertEqual(gerufen, [1])
      self.assertNotIn("entnehmen", t.warnung.text())

   def test_kachel_plan_fuer_anderen_akku(self):
      kan, t = self.kachel()
      plaene_setzen([PLAN64])
      t._refresh()
      self.assertNotIn("entnehmen", t.warnung.text())
      self.assertIn("Ladelotse: Akku G64 (Erstaufnahme) ist für diesen Kanal vorgesehen", t.warnung.text())

   def test_texte_englisch(self):
      from pyalc7t import texte as T
      self.assertEqual(T.t("kachel0931.plan_vorgesehen", "en", akku="64", zweck="First check-in"),
                       "Charging pilot: battery 64 (First check-in) is planned for this channel")
      self.assertTrue(T.t("kachel0931.entnommen_link", "en").startswith("done"))


# ------------------------------------------------------------------------------------- Punkt 2: Herkunft
class Herkunft(Basis):

   def test_do_start_setzt_von_app(self):
      """Start ohne vorheriges Programmieren (gleiches Programm, nach Partner-Stopp) → von der App gestartet."""
      from pyalc7t import alckanal as AK
      co = types.SimpleNamespace(start_pruefen=lambda k: "", read_Progr=lambda n: PROG_ENTLADEN_LADEN,
                                 write_KanAktivieren=lambda n, a: None, read_KanStatus=lambda n: 1)
      f = K(kanalnummer=2, Progr=PROG_ENTLADEN_LADEN, AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.6, ILad=1.3,
            IEntl=0.52, von_app=False, alc7t=types.SimpleNamespace(commobject=co))
      f._schreibsperre_grund = lambda: ""
      f._sammel_rueckfrage = lambda s: True
      f._erststart_rueckfrage = lambda: True
      f.reset_vars = lambda: None
      # Mac-App 0.9.3.1 (dritter Windows-Test): offene Aufzeichnung wird im Auftrag abgeschlossen / closed in the job
      f._akku_beim_befehl = lambda: ("", None)
      f._vorige_aufzeichnung_abschliessen = lambda *a: None
      f._warte_auf = lambda fn, v: None
      f.readconfig = lambda: None
      f._abweichung_melden = lambda liste: None
      f._auftrag = lambda text, arbeit, danach, fehler: (arbeit(), danach(True))
      erg = []
      AK.cls_kanal.do_start(f, lambda ok: erg.append(ok))
      self.assertEqual(erg, [True])
      self.assertTrue(f.von_app, "Kachel darf nicht „am Gerät gestartet“ zeigen / must not say 'started on device'")


# ------------------------------------------------------------------------------------- Punkt 3: Pläne
class Plaene(Basis):

   def test_konflikt_frage_kanal_und_partner(self):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      plaene_setzen([PLAN62])
      t = L.start_konflikt_frage(kan[2], "G63")       # K2 belegt die Endstufe von K1 / K2 takes K1's output stage
      self.assertIn("Plan Akku G62 (Pflegekette) wollte A7 · Kanal 1 nutzen", t)
      self.assertIn("Trotzdem starten?", t)
      self.assertEqual(L.start_konflikt_frage(kan[3], "G63"), "", "3 ist nicht Partner von 1 / 3 is no partner")
      self.assertEqual(L.start_konflikt_frage(kan[1], "G62"), "", "eigener Plan / own plan")
      self.assertIn("wanted to use", L.start_konflikt_frage(kan[1], "G63", "en"))

   def test_kachelstart_fragt(self):
      from PySide6 import QtWidgets
      from pyalc7t import kachel
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      kan[2].akku_nr = "G63"
      kan[2].akku_vor_start = lambda: "G63"
      ablauf = []
      kan[2].do_start = lambda fertig=None, soll_progr=None: ablauf.append("start2") or True
      plaene_setzen([PLAN64])
      t = kachel.Kachel(kan[2]); t._wahl = None
      fragen = self.frage_patchen(QtWidgets.QMessageBox.No)
      t.do_start()
      self.assertEqual(ablauf, [])
      self.assertIn("Plan Akku G64 (Erstaufnahme) wollte A7 · Kanal 1 nutzen", fragen[0])
      self.frage_patchen(QtWidgets.QMessageBox.Yes)
      t.do_start()
      self.assertEqual(ablauf, ["start2"])

   def bild(self, k2_laeuft=True):
      return {"geraete": [{"id": "g1", "verbunden": True, "kanaele": [
         {"nr": 1, "statuscode": 5, "laeuft": False, "akku": "60"},
         {"nr": 2, "statuscode": 2, "laeuft": k2_laeuft, "akku": "G63"},
         {"nr": 3, "statuscode": 2, "laeuft": True, "akku": "61"},
         {"nr": 4, "statuscode": 2, "laeuft": True, "akku": "G62"}]}]}

   def sicht(self, k2_laeuft=True):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[1], False, AKSTAT_AKKU_ANG)
      if k2_laeuft:
         setze(kan[2], **LAEUFT)
      setze(kan[3], **LAEUFT); setze(kan[4], **LAEUFT)
      g = geraet(kan)
      return [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def test_wartender_kanal_mit_ladendem_partner_ist_nicht_frei(self):
      from pyalc7t import lotse as L
      plaene_setzen([dict(PLAN64, zustand="frei_gemeldet", gemeldet="frei")])
      s = self.sicht()
      L._PARTNER_SEIT.clear()
      # erster Blick (z. B. direkt nach dem App-Start): noch kein Rückfall / first look: no fallback yet
      L.beobachten(self.bild(), lambda: s)
      p = next(x for x in L.plaene() if x["nummer"] == "G64")
      self.assertEqual(p["zustand"], "frei_gemeldet", "nicht flackern / no flicker")
      # Partner läuft nachweislich länger → zurück auf wartet / partner proven running → back to waiting
      for sch in list(L._PARTNER_SEIT):
         L._PARTNER_SEIT[sch] -= L.PARTNER_BESTAETIGT_S + 1
      L.beobachten(self.bild(), lambda: s)
      p = next(x for x in L.plaene() if x["nummer"] == "G64")
      self.assertEqual(p["zustand"], "wartet", "K2 lädt → K1 wartet / K2 charges → K1 waits")
      s = self.sicht(False)
      L.beobachten(self.bild(False), lambda: s)
      p = next(x for x in L.plaene() if x["nummer"] == "G64")
      self.assertEqual(p["zustand"], "frei_gemeldet")

   def test_folgeschritt_ziel_belegt_wird_neu_bewertet(self):
      from pyalc7t import lotse as L
      plaene_setzen([PLAN62, PLAN64])
      meld = []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      s = self.sicht()
      L.beobachten(self.bild(), lambda: s)
      p = next(x for x in L.plaene() if x["nummer"] == "G62")
      self.assertTrue(p.get("ziel_belegt"), p)
      self.assertIsNone(L.plan_kanal(p))
      self.assertIsNone(L.am_geraet(p), "kein „in Kanal 1 stecken“ mehr / no 'put into channel 1' any more")
      self.assertIn("vorgesehener Kanal belegt", L.plan_status(p))
      self.assertTrue(any("G62" in m and "wartet auf einen freien Kanal" in m for m in meld), meld)
      # Kanal 3 wird frei → neuer Vorschlag Kanal 3 (1 ist von Plan G64 reserviert, 2 lädt)
      # channel 3 becomes free → new suggestion channel 3 (1 reserved by plan G64, 2 charges)
      s[0].kanaele[3].KanStatus = KSTAT_INAKTIV; s[0].kanaele[3].Aufz = False
      b = self.bild(); b["geraete"][0]["kanaele"][2]["laeuft"] = False
      L.beobachten(b, lambda: s)
      p = next(x for x in L.plaene() if x["nummer"] == "G62")
      self.assertFalse(p.get("ziel_belegt"), p)
      self.assertEqual((p["ziel_gid"], p["ziel_kanal"]), ("g1", 3))
      self.assertTrue(any("neuer Vorschlag" in m for m in meld), meld)


# ------------------------------------------------------------------------------------- Punkt 4: gleichwertig
class Gleichwertig(Basis):

   def lage(self, akku_in=None):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[1], **ERHALTUNG); kan[1].akku_anzeige = "60"
      setze(kan[3], **LAEUFT); setze(kan[4], **LAEUFT)
      if akku_in:
         kan[akku_in].akku_nr = "G63"
         if akku_in == 2:
            setze(kan[2], False, AKSTAT_AKKU_ANG)
      g = geraet(kan)
      return kan, [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def test_fertiger_kanal_mit_entnahmehinweis(self):
      from pyalc7t import lotse as L, api_texte as AT
      kan, s = self.lage()
      e = L.bewerten(self.a, "leer_voll", s)
      self.assertEqual(e["vorschlag"]["kanal"], 1)
      self.assertEqual(e["vorschlag"]["hinweise"][0], "Kanal 1 oder Kanal 2 (gleichwertig, gemeinsame "
                       "Endstufe): Erhaltungsladung auf Kanal 1 wird beendet, Akku 60 entnehmen")
      reihe = [x["kanal"] for x in e["alle"]]
      self.assertEqual(reihe.index(2), reihe.index(1) + 1, "Paar steht beieinander / pair stays together")
      en = AT.lotse_en(L.bewerten(self.a, "leer_voll", s))
      self.assertIn("(equivalent, shared output stage)", en["vorschlag"]["hinweise"][0])

   def test_akku_steckt_schon_im_partner(self):
      from pyalc7t import lotse as L
      kan, s = self.lage(akku_in=2)
      e = L.bewerten(self.a, "leer_voll", s)
      self.assertEqual(e["vorschlag"]["kanal"], 2, "nichts umstecken / no re-plugging")
      self.assertIn("Erhaltungsladung auf Kanal 1 wird beendet, Akku 60 entnehmen", e["vorschlag"]["hinweise"][0])

   def test_ohne_fertigen_und_ohne_akku_unveraendert(self):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      e = L.bewerten(self.a, "leer_voll", [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)])
      self.assertFalse(any("gleichwertig" in h for x in e["alle"] for h in x["hinweise"]))


# ------------------------------------------------------------------------------------- Punkt 5: Ströme
class Stroeme(Basis):

   def test_belegter_bester_zeigt_stroeme(self):
      from PySide6 import QtWidgets
      from pyalc7t import lotse_dialog as LD
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      for k in (1, 3, 4):
         setze(kan[k], **LAEUFT)
      g = geraet(kan)
      d = LD.LotseDialog(types.SimpleNamespace(geraete=[g], ui=None))
      d.show(); self.addCleanup(d.close)
      d.nummer.setText("G64"); d.akku_laden()
      d.zweck_waehlen("voll")
      self.assertIsNone(d.wahl)
      self.assertIsNotNone(d.erg["belegt_besser"])
      self.assertGreater(d.ilad.value(), 0.05, "nicht 0,000 / not 0.000")
      self.assertAlmostEqual(d.ilad.value(), d.erg["belegt_besser"]["ilad"], places=3)


# ------------------------------------------------------------------------------------- Nachbefunde 11:55–12:00
def _bild(**kanaele):
   """Zustandsbild g1 mit Kanaleinträgen k1..k4 (dict je Kanal). / snapshot with channel entries."""
   ks = []
   for nr in (1, 2, 3, 4):
      d = dict(nr=nr, statuscode=1, laeuft=False, fertig=False, vorgang_fertig=False, akku="", spannung_v=0.0,
               dauer_s=0)
      d.update(kanaele.get("k%d" % nr, {}))
      ks.append(d)
   return {"geraete": [{"id": "g1", "verbunden": True, "kanaele": ks}]}


LAEUFT_B = dict(statuscode=2, laeuft=True)
ERHALTUNG_B = dict(statuscode=4, laeuft=True, vorgang_fertig=True)


class Nachbefunde(Basis):

   def sicht(self):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      return [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def test_erhaltung_ist_nicht_laedt(self):
      """(B) K2 nach Entl./Laden: Gerät „voll“, aktiv, 2 mA – API sagte „lädt“."""
      from pyalc7t import zustand as Z
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      geraet(kan)
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kd = Z.kanal_aus_werten(2, True, KSTAT_AKTIV, AKSTAT_AKKU_VOLL, STRR_LADEN, PROG_ENTLADEN_LADEN, 0, 1, 2.6,
                              1.38, 0.002, 0.02)
      self.assertEqual(kd["statuscode"], 2)
      Z.vorgang_fertig_setzen(kd, kan[2], True)
      self.assertEqual((kd["statuscode"], kd["vorgang_fertig"], kd["laeuft"]), (4, True, True))
      kd = Z.kanal_aus_werten(4, True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, PROG_REFRESH, 0, 1, 2.6,
                              1.42, 0.26, 0.54)
      setze(kan[4], **LAEUFT)
      Z.vorgang_fertig_setzen(kd, kan[4], True)
      self.assertEqual((kd["statuscode"], kd["vorgang_fertig"]), (2, False))

   def test_ungelesener_kanal_ist_unbekannt(self):
      """Pflegekette Akku 62: nach dem App-Neustart galt der noch nicht gelesene Kanal 4 als „bereit“."""
      from pyalc7t import zustand as Z
      self.assertEqual(Z.statuscode(True, KSTAT_UNKNOWN, AKSTAT_KEIN_AKKU, STRR_UNDEF), 0)
      from pyalc7t import lotse as L
      plaene_setzen([dict(PLAN62, zustand="laeuft", gesehen_laufen=True, schritt=0)])
      L.beobachten(_bild(k4=dict(statuscode=0)), None)
      self.assertEqual(L.plaene()[0]["zustand"], "laeuft", "unbekannt ≠ fertig / unknown ≠ finished")

   def test_schritt_erst_bei_vorgang_fertig(self):
      from pyalc7t import lotse as L
      plaene_setzen([dict(PLAN64, zustand="laeuft", gesehen_laufen=True)])
      L.beobachten(_bild(k1=dict(LAEUFT_B, akku="G64")), None)
      self.assertEqual(L.plaene()[0]["zustand"], "laeuft")
      L.beobachten(_bild(k1=dict(ERHALTUNG_B, akku="G64")), None)
      self.assertFalse(any(p["nummer"] == "G64" for p in L.plaene()), "Erstaufnahme fertig / done")

   def test_falscher_folgeschritt_wird_zurueckgenommen(self):
      """Plan Akku 62 stand auf „nächster Schritt, umstecken nach Kanal 1“, Kanal 4 frischte noch auf."""
      import datetime
      from pyalc7t import lotse as L
      start = (datetime.datetime.now() - datetime.timedelta(hours=6)).replace(microsecond=0).isoformat()
      plaene_setzen([dict(PLAN62, start=start, gesehen_laufen=True)])
      meld = []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      L.beobachten(_bild(k4=dict(LAEUFT_B, akku="G62", dauer_s=6 * 3600 - 60)), None)
      p = L.plaene()[0]
      self.assertEqual((p["zustand"], p["schritt"]), ("laeuft", 0))
      self.assertNotIn("ziel_kanal", p)
      self.assertTrue(any("arbeitet noch" in m for m in meld), meld)
      # anderer (neuer) Lauf auf dem Kanal → nicht zurücknehmen / another (new) run → keep
      plaene_setzen([dict(PLAN62, start=start, gesehen_laufen=True)])
      L.beobachten(_bild(k4=dict(LAEUFT_B, akku="G62", dauer_s=600)), None)
      self.assertEqual(L.plaene()[0]["zustand"], "naechster")

   def test_frei_meldung_mit_fertigem_partner(self):
      """(A) und Entscheidung: Partner in Erhaltung blockiert nicht."""
      from pyalc7t import lotse as L
      plaene_setzen([PLAN64])
      s = self.sicht()
      L.beobachten(_bild(k2=dict(ERHALTUNG_B, akku="G63")), lambda: s)
      self.assertEqual(L.plaene()[0]["zustand"], "frei_gemeldet")


class PartnerFertigAutomatisch(Basis):
   """Mathias 28.12.: wartender Plan auf X, Partner Y fertig → Y beenden, X starten, „Akku aus Y entnehmen“."""

   def sicht(self):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      g = geraet(kan)
      return [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def lauf(self, plan, **kanaele):
      from pyalc7t import lotse as L
      L._AUTO_VERSUCH.clear()
      plaene_setzen([plan])
      gestartet, meld = [], []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      s = self.sicht()
      L.beobachten(_bild(**kanaele), lambda: s, lambda *a: gestartet.append(a) or True)
      return gestartet, meld

   def test_startet_wenn_akku_steckt(self):
      for zu in ("wartet", "frei_gemeldet"):
         g, m = self.lauf(dict(PLAN64, zustand=zu), k1=dict(spannung_v=1.25), k2=dict(ERHALTUNG_B, akku="G63"))
         self.assertEqual(g, [("G64", "erstaufnahme", "g1", 1)], zu)

   def test_ohne_akku_nur_meldung(self):
      g, m = self.lauf(PLAN64, k1=dict(spannung_v=0.0), k2=dict(ERHALTUNG_B, akku="G63"))
      self.assertEqual(g, [])
      # Mac-App 0.9.3.1 (Mathias): statt bloß „einlegen“ der Kontakt-/Tiefentlade-Hinweis mit Alternative
      self.assertTrue(any("Kein Akku erkannt – oder Akku G64 ist tiefentladen" in x for x in m), m)

   def test_partner_arbeitet_noch(self):
      g, m = self.lauf(PLAN64, k1=dict(spannung_v=1.25), k2=dict(LAEUFT_B, akku="G63"))
      self.assertEqual(g, [], "nie unterbrechen / never interrupt")

   def test_kein_partner_kein_start(self):
      g, m = self.lauf(dict(PLAN64, kanal=3), k3=dict(spannung_v=1.25), k4=dict(ERHALTUNG_B, akku="G63"))
      self.assertEqual(g, [], "3/4 haben keine gemeinsame Endstufe / no shared output stage")

   def test_starter_im_programmfenster(self):
      from pyalc7t import lotse as L, lotse_quelle as LQ
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002)
      kan[2].akku_nr = "G63"
      setze(kan[1], False, AKSTAT_AKKU_ANG); kan[1].UMess = 1.25
      g = geraet(kan)
      alc = types.SimpleNamespace(geraete=[g])
      ablauf, meld = [], []
      alt_m = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt_m)

      def stop(cb=None):
         ablauf.append("stop2"); kan[2].KanStatus = KSTAT_INAKTIV
         if cb:
            cb(True)
         return True
      kan[2].do_stop = stop
      alt = LQ.programmieren_und_starten
      LQ.programmieren_und_starten = lambda k, a, prog, ilad, ientl, fertig, *x: ablauf.append(("start", k.kanalnummer))
      self.addCleanup(setattr, LQ, "programmieren_und_starten", alt)
      plaene_setzen([PLAN64])
      self.assertTrue(LQ.partner_beenden_und_starten(alc, "G64", "erstaufnahme", "g1", 1))
      self.assertEqual(ablauf, ["stop2", ("start", 1)])
      self.assertTrue(any("Akku G63 aus A7 · Kanal 2 entnehmen – er wird nicht mehr geladen" in x for x in meld), meld)
      # Partner arbeitet noch bzw. kein Akku in X → nichts / partner still working or no battery → nothing
      ablauf.clear()
      setze(kan[2], **LAEUFT)
      self.assertFalse(LQ.partner_beenden_und_starten(alc, "G64", "erstaufnahme", "g1", 1))
      setze(kan[2], True, AKSTAT_AKKU_VOLL, progr=PROG_ENTLADEN_LADEN, i=0.002); kan[1].UMess = 0.0
      self.assertFalse(LQ.partner_beenden_und_starten(alc, "G64", "erstaufnahme", "g1", 1))
      self.assertEqual(ablauf, [])


# ------------------------------------------------------------------------------------- Tiefentladen / Kontakt
def akku_typ_anlegen(nr, typ, name, zellen=1, cnenn=2.0):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


class Tiefentladen(Basis):

   def test_hinweis_je_chemie(self):
      from pyalc7t import lotse as L
      ni = L.tiefentladen_hinweis(self.a, 0.126, "erstaufnahme")
      self.assertEqual(ni[0], "auffrischen")
      self.assertIn("Auffrischen wäre statt „Erstaufnahme“ besser", ni[1])
      self.assertEqual(L.tiefentladen_hinweis(self.a, 0.126, "auffrischen")[0], "kontakt")
      self.assertIsNone(L.tiefentladen_hinweis(self.a, 1.25, "voll"))
      li = akku_typ_anlegen("G0931LI", AKKU_TYP_LIION, "Li-Ion 18650 (G0931)")
      h = L.tiefentladen_hinweis(li, 1.9, "voll")
      self.assertEqual(h[0], "nicht_laden")
      self.assertIn("nicht laden (Sicherheit)", h[1])
      self.assertNotIn("Auffrischen", h[1])
      blei = akku_typ_anlegen("G0931PB", AKKU_TYP_BLEI, "Blei 6 V (G0931)", zellen=3, cnenn=4.0)
      h = L.tiefentladen_hinweis(blei, 4.0, "voll")
      self.assertEqual(h[0], "blei")
      self.assertIn("sulfatiert", h[1])
      from pyalc7t import texte as T
      self.assertIn("do not charge (safety)", T.uebersetzen("Ladelotse: " + L.tiefentladen_hinweis(li, 1.0)[1], "en"))

   def sicht(self, k1_frei=True):
      from pyalc7t import lotse as L
      kan = {k: kanal(k) for k in (1, 2, 3, 4)}
      setze(kan[2], **LAEUFT); setze(kan[4], **LAEUFT)
      if not k1_frei:
         setze(kan[1], **LAEUFT)
      g = geraet(kan)
      return [L.Geraetesicht("g1", 1, "A7", g.commobject, kan, True, True)]

   def test_alternativen(self):
      from pyalc7t import lotse as L, texte as T
      s = self.sicht()
      t = L.auffrischen_alternativen(self.a, s, "g1", 1)
      self.assertTrue(t.startswith("Besser Auffrischen – geht auf A7 · Kanal 1 (hier)"), t)
      self.assertIn("A7 · Kanal 3 (frei)", t)
      self.assertIn("(here)", T.uebersetzen(t, "en"))
      self.assertIn("better refresh", T.uebersetzen("Ladelotse: " + t, "en"))
      # jetziger Kanal kann es nicht (nicht im Ergebnis) → nur die anderen / current one cannot → only the others
      t = L.auffrischen_alternativen(self.a, s, "g9", 7)
      self.assertNotIn("(hier)", t)

   def test_auto_start_tiefentladen_wartet_mit_hinweis(self):
      """Akku 64: 0,126 V – kein Auto-Start, Hinweis + Vorschlag Auffrischen; nach dem Umstellen startet er."""
      from pyalc7t import lotse as L
      L._AUTO_VERSUCH.clear()
      plaene_setzen([PLAN64])
      meld, gestartet = [], []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      s = self.sicht()
      bild = _bild(k1=dict(spannung_v=0.126), k2=dict(ERHALTUNG_B, akku="G63"))
      L.beobachten(bild, lambda: s, lambda *a: gestartet.append(a) or True)
      self.assertEqual(gestartet, [])
      p = L.plaene()[0]
      self.assertEqual(p.get("vorschlag_zweck"), "auffrischen")
      self.assertIn("tiefentladen", p.get("spannung_hinweis", ""))
      self.assertIn("Besser Auffrischen", p.get("auffrischen_alternative", ""))
      self.assertIn("spannung_hinweis_en", L.plan_api(p))
      self.assertTrue(any("Besser Auffrischen" in m for m in meld), meld)
      n = len(meld)
      L.beobachten(bild, lambda: s, lambda *a: gestartet.append(a) or True)
      self.assertEqual(len(meld), n, "nur einmal melden / report once")
      self.assertTrue(L.plan_zweck_aendern("G64", "auffrischen"))
      L.beobachten(bild, lambda: s, lambda *a: gestartet.append(a) or True)
      self.assertEqual(gestartet, [("G64", "auffrischen", "g1", 1)])

   def test_lithium_nie_auto_start(self):
      from pyalc7t import lotse as L
      akku_typ_anlegen("G0931LI2", AKKU_TYP_LIION, "Li-Ion 18650 (G0931)")
      L._AUTO_VERSUCH.clear()
      plaene_setzen([dict(PLAN64, nummer="G0931LI2", zweck="voll")])
      gestartet = []
      s = self.sicht()
      L.beobachten(_bild(k1=dict(spannung_v=2.0), k2=dict(ERHALTUNG_B, akku="G63")), lambda: s,
                   lambda *a: gestartet.append(a) or True)
      self.assertEqual(gestartet, [])
      self.assertIn("nicht laden", L.plaene()[0].get("spannung_hinweis", ""))


class AppStart(Basis):
   """Installation 28.12., 12:58: ungelesene Kanäle nach dem App-Start → keine „belegt – neuer Vorschlag“-Meldung."""

   def test_ungelesen_keine_neubewertung(self):
      from pyalc7t import lotse as L
      p62 = dict(PLAN62, zustand="naechster", schritt=1, ziel_gid="g1", ziel_kanal=1, ziel_schritt=1)
      plaene_setzen([p62, PLAN64])
      meld = []
      alt = L.melden
      L.melden = lambda text, nr=None, *a, **k: meld.append(text)
      self.addCleanup(setattr, L, "melden", alt)
      L._ZIEL_SIG.clear()
      bild = _bild(k4=dict(statuscode=0, laeuft=False, akku="62"))
      s = []
      L.beobachten(bild, lambda: s, None)
      self.assertFalse(any("neuer Vorschlag" in m or "wartet auf einen freien" in m for m in meld), meld)


if __name__ == "__main__":
   unittest.main()
