# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (achter Windows-Test, zweiter Nachtrag): Endursache und Ergebnis des letzten Vorgangs.
#   1. „von Hand beendet“ nur nach eigenem Stopp (Programm/Webseite/API/Lotse); endet das Gerät selbst (Kanal inaktiv,
#      Akku „angeschlossen“, kein A-Befehl des Programms) → „vom Gerät beendet“ – auch für Pflegekette und Mitteilung.
#   2. Die Kachel zeigt danach statt „bereit“ das Ergebnis (Farbe passend), dauerhaft gemerkt, auch nach Neustart,
#      bis der Akku entnommen wird („kein Akku“) oder ein neuer Vorgang läuft; Zustandsbild/API/Einfach-Seite gleich.
#   3. Dienst ohne Bildschirm (Pi) genauso.
# Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle; eigenes HOME im Scratch-Ordner.
# 0.9.3 (eighth Windows test, second addendum): end cause and result of the last run.
#   1. "stopped by hand" only after an own stop; if the device ends by itself → "ended by the device" – also for the
#      care chain and the notification.
#   2. Afterwards the tile shows the result instead of "ready" (matching colour), remembered permanently, also after a
#      restart, until the battery is removed or a new run starts; snapshot/API/simple page alike.
#   3. Headless service (Pi) the same.
# Emulator only (pseudo terminal), never a real port; own HOME in the scratch folder.
import json, os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets
from pyalc7t import emulator as E
from pyalc7t.alccore import *
from pyalc7t import letztes_ergebnis as LE, texte as T

APP = None; ALC = None; EMU = None
PFLEGE = []
WORK = os.path.join(os.environ["HOME"], "work")


def warte(bed, frist=20.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      if QtWidgets.QApplication.instance():
         QtWidgets.QApplication.processEvents()
      try:
         if bed():
            return True
      except Exception:
         pass
      time.sleep(0.03)
   return False


def setUpModule():
   global APP, ALC, EMU
   from pyalc7t import plattform, alckanal, pflege
   plattform.mitteilung = lambda *a, **k: None                    # nie osascript / never osascript
   pflege.schritt_fertig = lambda kanal, erg: PFLEGE.append((kanal.kanalnummer, erg))
   os.makedirs(WORK, exist_ok=True)
   EMU = E.Alc7000Emulator(zeitraffer=1)
   for i in (1, 2):                                               # Kanäle 2 und 3 laufen am Gerät / run on the device
      EMU.kan[i].update(f=PROG_REFRESH, u=1, i=500, e=220, k=110, a=1, s=1, t=0)
      EMU.kan[i]["akku"].zellen = 1; EMU.kan[i]["akku"].soc = 0.5; EMU.kan[i]["akku"].vorhanden = True
   port, _ = E.pty_starten(EMU, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   ALCCONFIG.put("pyalc7t", "workdir", WORK); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
   alckanal.cls_kanal._akku_fragen = lambda self, text: None
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: None
   alckanal.cls_kanal._abweichung_melden = lambda self, liste: None
   from pyalc7t.pyalc7tmain import cls_alc7t

   class A:
      instance = ""
   ALC = cls_alc7t(A())
   assert warte(lambda: all(ALC.kanaele.get(s) is not None and ALC.kanaele[s].status == STAT_ENABLED
                            and ALC.kanaele[s].Progr != PROG_UNKNOWN for s in (1, 2, 3, 4)), 40)
   from pyalc7t import sammlungen as SA
   co = ALC.kanaele[1].alc7t.commobject
   SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")
   assert warte(lambda: all(ALC.kanaele[s].Aufz for s in (2, 3)), 30), "Kanäle 2/3 laufen nicht / not running"


def tearDownModule():
   if ALC is not None and hasattr(ALC, "do_Exit"):
      ALC.do_Exit()


def _a_befehle(kanal):
   """Vom Programm gesendete A-Befehle (Kanal aktivieren/deaktivieren) für kanal (1…4). / A commands sent."""
   return [b for b in EMU.log if b[:1] == b"A" and len(b) > 1 and b[1] == kanal - 1]


class A_Endursache(unittest.TestCase):
   def test_regeln(self):
      self.assertEqual(LE.ende_ergebnis(KSTAT_INAKTIV, AKSTAT_AKKU_ANG, False), "vom Gerät beendet")
      self.assertEqual(LE.ende_ergebnis(KSTAT_INAKTIV, AKSTAT_AKKU_ANG, True), "von Hand beendet")
      self.assertEqual(LE.ende_ergebnis(KSTAT_INAKTIV, AKSTAT_AKKU_VOLL, True), "Akku voll")
      self.assertEqual(LE.ende_ergebnis(KSTAT_INAKTIV, AKSTAT_AKKU_ANG, True, cgr=True), "Abbruch: Kapazitätsgrenze")
      self.assertEqual(LE.ende_ergebnis(KSTAT_INAKTIV, AKSTAT_AKKU_ANG, False, igr=True, igr_richtung="Ladestrom"),
                       "Abbruch: Ladestrom zu hoch")
      self.assertEqual(LE.schluessel_aus("vom Gerät beendet"), "geraet")
      self.assertIsNone(LE.schluessel_aus("kein Akku"))
      self.assertEqual(T.t("ergebnis.geraet", "en"), "ended by the device")
      self.assertEqual(T.uebersetzen("vom Gerät beendet", "en"), "ended by the device")

   def test_1_geraet_beendet_selbst(self):
      """Realfall Kanal 1 vom 27.12. nachgestellt: Ende am Gerät ohne A-Befehl → „vom Gerät beendet“.
      real case re-enacted: end on the device without an A command → "ended by the device"."""
      k = ALC.kanaele[2]
      vorher = len(_a_befehle(2))
      EMU.am_geraet_beenden(2, s=1)                                # a=0, Akku „angeschlossen“ / battery connected
      self.assertTrue(warte(lambda: not k.Aufz, 20))
      self.assertEqual(len(_a_befehle(2)), vorher)                 # kein A-Befehl des Programms / no own A command
      self.assertEqual(LE.holen("g1/k2")["ergebnis"], "vom Gerät beendet")
      # Mac-App 0.9.3.1: Rückruf kommt über ui_call (Ereignisschleife) → warten / callback via ui_call → wait
      self.assertTrue(warte(lambda: (2, "vom Gerät beendet") in PFLEGE, 10), PFLEGE)
      self.assertTrue(warte(lambda: (k.kwidget.refresh() or True) and k.kwidget.zustand.text() == "vom Gerät beendet"))

   def test_2_stopp_per_app(self):
      k = ALC.kanaele[3]
      self.assertTrue(warte(lambda: not k.busy, 10))
      k.do_stop()
      self.assertTrue(warte(lambda: not k.Aufz and not k.busy, 20))
      self.assertTrue(_a_befehle(3))
      self.assertEqual(LE.holen("g1/k3")["ergebnis"], "von Hand beendet")
      # Mac-App 0.9.3.1: Rückruf kommt über ui_call (Ereignisschleife) → warten / callback via ui_call → wait
      self.assertTrue(warte(lambda: (3, "von Hand beendet") in PFLEGE, 10), PFLEGE)


class B_Anzeige(unittest.TestCase):
   def test_3_zustandsbild_und_neustart(self):
      from pyalc7t import zustand, einfach
      warte(lambda: LE.holen("g1/k2") and LE.holen("g1/k3"), 5)
      bild = zustand.aus_app(ALC, mit_kurven=False)
      geraete = bild[0]                                            # (geraete, kurven)
      ks = {k["nr"]: k for k in geraete[0]["kanaele"]}
      self.assertEqual(ks[2]["statuscode"], 1)                     # Gerätecode bleibt / device code stays
      self.assertEqual((ks[2]["status"], ks[2]["status_en"], ks[2]["anzeige_code"]),
                       ("vom Gerät beendet", "ended by the device", 5))
      self.assertEqual(ks[3]["status_en"], "stopped by hand")
      # Mac-App 0.9.3 (neunter Windows-Test): Farbe wie die Kachel – von Hand grau (Code 1), nicht grün
      # 0.9.3 (ninth Windows test): colour as the tile – by hand grey (code 1), not green
      self.assertEqual(ks[3]["anzeige_code"], 1)
      self.assertEqual(einfach.kachel(geraete[0], ks[3], "en")["ampel"], "frei")
      kd = einfach.kachel(geraete[0], ks[2], "en")
      self.assertEqual(kd["ampel"], "fertig")
      self.assertEqual(kd["hinweis"], "ended by the device")
      # Neustart: Zwischenspeicher weg, Datei bleibt / restart: cache gone, file stays
      LE._CACHE["daten"] = None
      with open(os.path.join(__import__("pyalc7t.plattform", fromlist=["x"]).daten_ordner(), LE.DATEI)) as f:
         self.assertEqual(json.load(f)["g1/k2"]["ergebnis"], "vom Gerät beendet")
      self.assertEqual(LE.anzeige("g1/k2", KSTAT_INAKTIV, AKSTAT_AKKU_ANG, "de")[1:], ("voll", 5, "vom Gerät beendet"))
      # Gerätemeldung „voll“ hat Vorrang / device state "full" wins
      self.assertIsNone(LE.anzeige("g1/k2", KSTAT_INAKTIV, AKSTAT_AKKU_VOLL))
      T.sprache_setzen("en")
      try:
         k = ALC.kanaele[3]; k.kwidget.refresh()
         self.assertEqual(k.kwidget.zustand.text(), "stopped by hand")
      finally:
         T.sprache_setzen("de")

   def test_4_akku_entnommen(self):
      k = ALC.kanaele[2]
      EMU.kan[1]["akku"].vorhanden = False
      self.assertTrue(warte(lambda: LE.holen("g1/k2") is None, 20))
      self.assertTrue(warte(lambda: (k.kwidget.refresh() or True) and k.kwidget.zustand.text() == "kein Akku"))

   def test_5_neuer_vorgang_loescht(self):
      LE.merken("g9/k1", "Akku voll")
      LE.pruefen("g9/k1", KSTAT_AKTIV, AKSTAT_AKKU_ANG)
      self.assertIsNone(LE.holen("g9/k1"))
      LE.merken("g9/k1", "Abbruch: Kapazitätsgrenze")
      self.assertEqual(LE.anzeige("g9/k1", KSTAT_INAKTIV, AKSTAT_AKKU_ANG, "en")[1:],
                       ("warnung", 6, "aborted – capacity limit"))
      LE.loeschen("g9/k1")


DIENST_CODE = r"""
import os, sys, time
sys.path.insert(0, %r)
from pyalc7t import emulator as E, dienst as D, schnittstellen as S, letztes_ergebnis as LE
emu = E.Alc7000Emulator(zeitraffer=1)
for i in (0, 1):
   emu.kan[i].update(f=5, u=1, i=500, e=220, k=110, a=1, s=1, t=0)
   emu.kan[i]["akku"].zellen = 1; emu.kan[i]["akku"].soc = 0.5; emu.kan[i]["akku"].vorhanden = True
port, _ = E.pty_starten(emu, verzoegerung=0.002)
def warte(bed, frist=20):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      try:
         if bed(): return True
      except Exception: pass
      time.sleep(0.05)
   return False
d = D.Dienst(dict(intervall_s=0.3, ordner=os.path.join(os.environ["HOME"], "dmess")),
             [dict(name="P", modell="alc7000", port=port)], S.laden("/nix"), melden=lambda t: None)
d.starten()
try:
   f = d.faeden[0]
   assert warte(lambda: f.verbunden and 1 in f.dateien and 2 in f.dateien), "laeuft nicht"
   n = len([b for b in emu.log if b[:1] == b"A"])
   emu.am_geraet_beenden(1, s=1)
   assert warte(lambda: 1 not in f.dateien, 10)
   assert len([b for b in emu.log if b[:1] == b"A"]) == n
   ok, _t = f.befehl(2, "stopp"); assert ok
   assert warte(lambda: 2 not in f.dateien, 10)
   print("K1", LE.holen("g1/k1")["ergebnis"]); print("K2", LE.holen("g1/k2")["ergebnis"])
   assert warte(lambda: (d.aktualisieren() or True) and d.zustand.geraet("g1")["kanaele"][0].get("status") == "vom Gerät beendet", 10)
   print("BILD", d.zustand.geraet("g1")["kanaele"][0].get("status_en"))
finally:
   d.stoppen()
print("OK")
""" % os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")


class D_WieKachel(unittest.TestCase):
   def test_7_voll_leer_kein_akku(self):
      """Zustandsbild wie die Kachel: Gerät meldet voll → „voll“/„full“ (nicht „fertig“), leer → „leer“ (blau, Code 4),
      kein Akku → „kein Akku“. / snapshot as the tile: full → "full", empty → "empty" (blue), no battery."""
      from pyalc7t import zustand as Z
      kd = Z.kanal_aus_werten(1, True, KSTAT_INAKTIV, AKSTAT_AKKU_VOLL, STRR_UNDEF, 1, 1, 4, 2.0, 5.8, 0, 2.0)
      LE.feld_setzen(kd, "g7/k1", KSTAT_INAKTIV, AKSTAT_AKKU_VOLL)
      self.assertEqual((kd["statuscode"], kd["status"], kd["status_en"], kd["anzeige_code"]), (5, "voll", "full", 5))
      kd = Z.kanal_aus_werten(1, True, KSTAT_INAKTIV, AKSTAT_AKKU_LEER, STRR_UNDEF, 1, 1, 4, 2.0, 4.0, 0, 2.0)
      LE.feld_setzen(kd, "g7/k1", KSTAT_INAKTIV, AKSTAT_AKKU_LEER)
      self.assertEqual((kd["status_en"], kd["anzeige_code"]), ("empty", 4))
      kd = Z.kanal_aus_werten(1, True, KSTAT_INAKTIV, AKSTAT_KEIN_AKKU, STRR_UNDEF, 1, 1, 4, 2.0, 0, 0, 0)
      LE.feld_setzen(kd, "g7/k1", KSTAT_INAKTIV, AKSTAT_KEIN_AKKU)
      self.assertEqual((kd["statuscode"], kd["status"], kd["status_en"]), (1, "kein Akku", "no battery"))

   def test_8_akku_nach_ende(self):
      """API „akku“ wie die Kachel: nach dem Ende bleibt der gezeigte Akku. / battery stays after the end."""
      from pyalc7t import zustand
      k = ALC.kanaele[4]
      alt = (k.akku_nr, k.akku_anzeige)
      try:
         k.akku_nr, k.akku_anzeige = "", "77"
         ks = {x["nr"]: x for x in zustand.aus_app(ALC, mit_kurven=False)[0][0]["kanaele"]}
         self.assertEqual(ks[4]["akku"], "77")
      finally:
         k.akku_nr, k.akku_anzeige = alt


class C_Dienst(unittest.TestCase):
   def test_6_dienst_geraet_und_stopp(self):
      """Dienst ohne Bildschirm (eigener Prozeß, eigenes HOME): Ende am Gerät → „vom Gerät beendet“, Stopp per Befehl
      → „von Hand beendet“. / headless service (own process and HOME): device end → "ended by the device", stop by
      command → "stopped by hand"."""
      import subprocess, tempfile
      home = tempfile.mkdtemp(dir=os.environ["HOME"])
      r = subprocess.run([sys.executable, "-c", DIENST_CODE], capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, HOME=home))
      self.assertIn("OK", r.stdout, r.stdout[-1500:] + r.stderr[-2500:])
      self.assertIn("K1 vom Gerät beendet", r.stdout)
      self.assertIn("K2 von Hand beendet", r.stdout)
      self.assertIn("BILD ended by the device", r.stdout)


if __name__ == "__main__":
   unittest.main()
