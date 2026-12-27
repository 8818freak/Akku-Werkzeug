# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Gerätebefund 27.12.2026 (ALC 7000, Kanal 1, Akku 58) nachgestellt – Vorgänge auf jedem Kanal
# erkennen: Abbruch „kein Akku“ gleich nach dem Start, am Gerät neu gestartetes Auffrischen mit kaum Strom, am Gerät
# umgestelltes Programm, unbekannter Akku; dazu der Spitzenfilter für Umax/Umin/Delta-Peak (Vorgang 12, Akku 53).
# Nur Emulator (Pseudo-Terminal /dev/ttys*), nie eine echte Schnittstelle; keine Mitteilungen (osascript) im Test.
# 0.9.2: device finding 2026-12-27 re-enacted – detect processes on every channel: "no battery" abort right after
# the start, refresh restarted on the device with hardly any current, program changed on the device, unknown battery;
# plus the spike filter for Umax/Umin/delta peak (process 12, battery 53). Emulator only, never a real port.
import os, sys, time, types, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets
from pyalc7t import emulator as E
from pyalc7t.alccore import *

APP = None; ALC = None; EMU = None
MITTEILUNGEN = []; FRAGEN = []


def pumpen(sek):
   ende = time.monotonic() + sek
   while time.monotonic() < ende:
      QtWidgets.QApplication.processEvents(); time.sleep(0.02)


def warte(bed, frist=20.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      QtWidgets.QApplication.processEvents()
      try:
         if bed():
            return True
      except Exception:
         pass
      time.sleep(0.03)
   return False


def logbuch(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [(r["art"], r["text"]) for r in c.execute("SELECT art, text FROM logbuch WHERE nummer=? ORDER BY id", (nr,))]


def vorgaenge(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [dict(r) for r in c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id", (nr,))]


def setUpModule():
   global APP, ALC, EMU
   from pyalc7t import plattform, alckanal
   plattform.mitteilung = lambda titel, text, art="info": MITTEILUNGEN.append((titel, text, art))   # nie osascript
   alckanal.PROGR_NACHLESEN_S = 0.5
   EMU = E.Alc7000Emulator(zeitraffer=1)
   port, _ = E.pty_starten(EMU, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port                      # nur Pseudo-Terminals / pseudo terminals only
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   w = os.path.join(os.environ["HOME"], "work"); os.makedirs(w, exist_ok=True)
   ALCCONFIG.put("pyalc7t", "workdir", w); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
   # Rückfragen nicht modal blockieren lassen, nur mitschreiben / never block on questions, just record them
   alckanal.cls_kanal._akku_fragen = lambda self, text: FRAGEN.append((self.kanalnummer, text))
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: FRAGEN.append((self.kanalnummer, text))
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


def tearDownModule():
   if ALC is not None:
      ALC.do_Exit() if hasattr(ALC, "do_Exit") else None
      pumpen(1.0)


def programm_starten(k, prog):
   """Programm einstellen und über die Schnittstelle starten (wie Schnellstart/Kachel). / set and start a program."""
   ok = []
   k.do_config_program(prog, lambda x: ok.append(x))
   assert warte(lambda: ok and not k.busy, 20), "Programm nicht eingestellt"
   ok.clear()
   k.do_start(lambda x: ok.append(x), soll_progr=prog)
   assert warte(lambda: ok and not k.busy, 25), "nicht gestartet"
   assert ok[0], "Start abgelehnt"


class Befund27Dez(unittest.TestCase):
   def test_1_abbruch_kein_akku_dann_auffrischen_am_geraet(self):
      """Kanal 1: App startet Entl./Laden für Akku 58, Gerät meldet sofort „aktiv, kein Akku“ (0,092 V, 0 mA); dann
      wird am Gerät Auffrischen gestartet (3 mA Pulse, Kanal bleibt aktiv) – muß als Vorgang ankommen und enden.
      channel 1: app starts discharge/charge, device reports "active, no battery"; refresh started on the device."""
      k = ALC.kanaele[1]
      k.akku_nr = "58"; k.akku_anzeige = "58"
      EMU.abbruch_kein_akku(1, beim_start=True)
      programm_starten(k, PROG_ENTLADEN_LADEN)
      self.assertTrue(warte(lambda: any(a == "warnung" and "kein Akku" in t for a, t in logbuch("58")), 15), logbuch("58"))
      self.assertFalse(k.Aufz, "ohne Akku darf keine Aufzeichnung laufen / no recording without battery")
      self.assertTrue(any("kein Akku" in m[0] for m in MITTEILUNGEN), MITTEILUNGEN)
      # am Gerät „Auffrischen“ mit kaum Strom (wie 04:56–05:02 Uhr: 1–4 mA) / refresh on the device, hardly any current
      EMU.am_geraet_starten(1, PROG_REFRESH, strom_ma=3)
      self.assertTrue(warte(lambda: k.Aufz, 20), "am Gerät gestarteter Vorgang nicht erkannt / not detected")
      self.assertTrue(k.am_geraet)
      self.assertEqual(k.Progr, PROG_REFRESH)
      lb = logbuch("58")
      self.assertTrue(any(a == "ende" and "nicht angelaufen" in t for a, t in lb), lb)       # alter Start geschlossen
      self.assertTrue(any(a == "start" and "am Gerät gestartet" in t and "Auffrischen" in t for a, t in lb), lb)
      self.assertEqual([f for f in FRAGEN if f[0] == 1], [], "Akku 58 ist zugeordnet – keine Rückfrage")
      pumpen(1.0)
      EMU.am_geraet_beenden(1, s=2)
      self.assertTrue(warte(lambda: not k.Aufz, 20))
      v = vorgaenge("58")
      self.assertEqual(len(v), 1, v)
      self.assertEqual(v[0]["programm"], "Auffrischen")
      self.assertTrue(any(a == "ende" and "Auffrischen beendet" in t for a, t in logbuch("58")), logbuch("58"))

   def test_2_programm_am_geraet_umgestellt(self):
      """Kanal 2: Laden vom Programm, dann am Gerät auf Entl./Laden umgestellt, ohne daß „inaktiv“ dazwischen kommt.
      channel 2: charging from the app, then changed to discharge/charge on the device without "inactive"."""
      k = ALC.kanaele[2]
      k.akku_nr = "60"; k.akku_anzeige = "60"
      programm_starten(k, PROG_LADEN)
      self.assertTrue(warte(lambda: k.Aufz, 20))
      self.assertFalse(k.am_geraet)
      pumpen(0.8)
      EMU.am_geraet_starten(2, PROG_ENTLADEN_LADEN)
      self.assertTrue(warte(lambda: len(vorgaenge("60")) == 1, 20), logbuch("60"))
      self.assertIn("am Gerät umgestellt", vorgaenge("60")[0]["ergebnis"])
      self.assertTrue(warte(lambda: k.Aufz and k.Progr == PROG_ENTLADEN_LADEN, 20))
      self.assertTrue(k.am_geraet)
      self.assertEqual(k.akku_nr, "60", "Zuordnung bleibt für den Folgevorgang / assignment kept")
      self.assertTrue(any(a == "start" and "am Gerät gestartet" in t for a, t in logbuch("60")), logbuch("60"))
      k.do_stop(); self.assertTrue(warte(lambda: not k.Aufz and not k.busy, 20))
      self.assertEqual(len(vorgaenge("60")), 2)

   def test_3_unbekannter_akku_am_geraet(self):
      """Kanal 3: Vorgang am Gerät gestartet, kein Akku zugeordnet → Rückfrage „unbekannter Akku – zuordnen?“;
      nach der Zuordnung bekommt der Akku Vorgang und Ende. / unknown battery → question; after assigning: run + end."""
      k = ALC.kanaele[3]
      k.akku_nr = ""; k.akku_anzeige = ""
      EMU.am_geraet_starten(3, PROG_LADEN)
      self.assertTrue(warte(lambda: k.Aufz, 20))
      self.assertTrue(warte(lambda: any(f[0] == 3 for f in FRAGEN), 10), FRAGEN)
      self.assertIn("am Gerät gestartet", [f for f in FRAGEN if f[0] == 3][0][1])
      k.akku_nr = "77"; k.akku_anzeige = "77"            # Nutzer ordnet zu / user assigns
      pumpen(0.5)
      EMU.am_geraet_beenden(3, s=2)
      self.assertTrue(warte(lambda: not k.Aufz, 20))
      v = vorgaenge("77")
      self.assertEqual(len(v), 1, v)
      self.assertEqual(v[0]["ergebnis"], "Akku voll")


class Spitzenfilter(unittest.TestCase):
   def test_kurvenachse_ohne_leerlaufspitze(self):
      """Vorgang 12 (Akku 53): 17,9 V bei 3 mA darf nicht Umax werden, die echte erste Entladespannung bleibt Umin.
      process 12: 17.9 V at 3 mA must not become Umax; the real first discharge voltage stays Umin."""
      from pyalc7t import kurvenachse as KA
      us = [1.351, 0.666] + [1.475 - 0.0001 * n for n in range(100)] + [17.9, 0.92, 1.48, 1.469]
      is_ = [0.009, 0.102] + [0.300] * 100 + [0.003, 0.001, 0.447, 0.300]
      kw = KA.kennwerte(us, is_, 0.3)
      self.assertAlmostEqual(kw["umax"], 1.48, 3)
      self.assertAlmostEqual(kw["umin"], 0.666, 3)

   def test_speichern_bereinigt(self):
      """kennwerte_bereinigt: Umax/Umin aus der Datei, Delta-Peak höchstens Umax − Umin. / cleaned key values."""
      from pyalc7t import akkudb
      p = os.path.join(os.environ["HOME"], "v12.amw")
      with open(p, "w") as f:
         f.write("# Ladestrom:    0.300 A\n# Entladestrom: 0.120 A\n")
         for n in range(60):
            f.write("  %06d        %2.3f      %1.3f\n" % (n * 24, 1.40 + 0.001 * n, 0.300))
         f.write("  %06d        %2.3f      %1.3f\n" % (1500, 17.9, 0.003))
      umax, umin, dp = akkudb.kennwerte_bereinigt(p, 17.9, 0.666, 16.431)
      self.assertLess(umax, 1.5)
      self.assertLess(dp, 0.1)

   def test_messpunkt_online(self):
      """Online: Leerlaufspitze und stromlose Punkte zählen nicht für Umax/Delta-Peak. / online spike filter."""
      from pyalc7t import alckanal
      ns = types.SimpleNamespace(IRichtg=STRR_LADEN, ILad=0.3, IEntl=0.12, IMess=0.003, UMess=17.9, AnzZellen=1,
                                 AKTyp=AKKU_TYP_NICD_NIMH)
      self.assertFalse(alckanal.cls_kanal._messpunkt_gueltig(ns))
      ns.IMess, ns.UMess = 0.300, 1.47
      self.assertTrue(alckanal.cls_kanal._messpunkt_gueltig(ns))
      ns.IMess = 0.0005
      self.assertFalse(alckanal.cls_kanal._messpunkt_gueltig(ns))


if __name__ == "__main__":
   unittest.main()
