# -*- coding: utf-8 -*-
# Mac-App 0.5.1: Programmauswahl in der Kachel springt nicht mehr zurück; Start nimmt die gemerkte Auswahl;
# Sicherheitsnetz nach dem Start (Zurücklesen, Vergleich). Alle Treiberfamilien: ALC 7000, ALC 8xxx, ALM, MC3000.
# Nur Emulatoren (Pseudo-Terminals /dev/ttys*, emulator:usb), nie eine echte Schnittstelle.
# program choice no longer jumps back; start uses the remembered choice; safety net after start. Emulators only.
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets, QtCore
from pyalc7t import emulator as E, treiberdatei as T
from pyalc7t.alccore import *

APP = None; ALC = None; EMU = {}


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


def setUpModule():
   global APP, ALC
   EMU["7000"] = E.Alc7000Emulator(zeitraffer=1)
   EMU["8500"] = E.Alc8xxxEmulator(zeitraffer=1)
   EMU["alm"] = E.AlmEmulator(variante="3", kanaele=1, zeitraffer=1, beschreibung=T.beschreibung("alm7004"))
   ports = {}
   for k, e in EMU.items():
      ports[k], _ = E.pty_starten(e, verzoegerung=0.002)
      assert ports[k].startswith("/dev/ttys"), ports[k]           # nur Pseudo-Terminals / pseudo terminals only
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   w = os.path.join(os.environ["HOME"], "work"); os.makedirs(w, exist_ok=True)
   ALCCONFIG.put("pyalc7t", "workdir", w); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=ports["7000"], name="A7"),
                                         dict(modell="alc8500-2", port=ports["8500"], name="A8"),
                                         dict(modell="skyrc-mc3000", port="emulator:usb", name="MC"),
                                         dict(modell="alm7004", port=ports["alm"], name="ALM")])
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: Meldungen.liste.append(a[1:3])))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
   from pyalc7t.pyalc7tmain import cls_alc7t
   from pyalc7t import alckanal
   if hasattr(alckanal, "cls_AlcMessageBox"):
      alckanal.cls_AlcMessageBox.exec = lambda self: Meldungen.liste.append(("Prüfung", self.text(), self.detailedText()))
   # Mac-App 0.9.3: Rückfragen „Akku zuordnen?“ nicht modal blockieren lassen – unter Last wurde ein Start ohne Akku
   # (test_abweichung_nach_start) gelegentlich als „am Gerät gestartet“ erkannt und der Test hing im Dialog.
   # 0.9.3: never block on the "assign battery?" questions – under load a start without a battery was sometimes
   # recognised as "started on the device" and the test hung in the dialog.
   alckanal.cls_kanal._akku_fragen = lambda self, text: Meldungen.liste.append(("Akku zuordnen?", text))
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: Meldungen.liste.append(("Übernahme?", text))
   for n in dir(alckanal):            # Abweichungsdialog nicht modal blockieren lassen / never block on the dialog
      c = getattr(alckanal, n)
      if isinstance(c, type) and hasattr(c, "_abweichung_melden"):
         c._abweichung_melden = lambda self, liste: Meldungen.abweichungen.append((self.schluessel, liste))

   class A:
      instance = ""
   ALC = cls_alc7t(A())
   assert warte(lambda: all(ALC.kanaele.get(s) is not None and ALC.kanaele[s].status == STAT_ENABLED
                            and ALC.kanaele[s].Progr != PROG_UNKNOWN for s in (1, 21, 31, 41)), 40), \
      {s: (getattr(ALC.kanaele.get(s), "status", None)) for s in (1, 21, 31, 41)}
   # ungeprüfte Treiber (MC3000, ALM) im Test freigeben, wie es der Nutzer im Menü täte / unlock as the user would
   from pyalc7t import sammlungen as SA
   for g in ALC.geraete:
      co = getattr(g, "commobject", None)
      if co is not None and getattr(co, "b", None) is not None:
         SA.freigeben(co.b, getattr(co, "seriennummer", "") or "", True)
         # 0.9.2: Erststart-Rückfrage als bestätigt merken / mark the first-start question as confirmed
         SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")


def tearDownModule():
   if ALC is not None:
      ALC.do_Exit() if hasattr(ALC, "do_Exit") else None
      pumpen(1.0)


class Meldungen:
   liste = []
   abweichungen = []


def anderes_programm(k):
   kw = k.kwidget
   erl = kw.erlaubte()
   for i in range(kw.programm.count()):
      p = kw.programm.itemData(i)
      if p != k.Progr and p in (PROG_ENTLADEN, PROG_LADEN, PROG_ENTLADEN_LADEN, PROG_REFRESH) and (erl is None or p in erl):
         return i, p
   raise AssertionError("kein anderes Programm")


def waehlen(k, i):
   kw = k.kwidget
   kw.programm.setCurrentIndex(i)
   kw.programm.activated.emit(i)          # wie ein Klick des Nutzers / like a user click


class Auswahl(unittest.TestCase):
   def _ablauf(self, s, mitschnitt=None):
      """Fehlerbild von Mathias: wählen → anderer Kanal geklickt (Fokus weg) → Abfrage → Start.
      Mathias' report: choose → other channel clicked → polling → start."""
      k = ALC.kanaele[s]; kw = k.kwidget
      warte(lambda: not k.busy, 10)
      if k.KanStatus == KSTAT_AKTIV:
         k.do_stop(); warte(lambda: k.KanStatus != KSTAT_AKTIV and not k.busy, 15)
      geraet_vorher = k.Progr
      i, p = anderes_programm(k)
      waehlen(k, i)
      self.assertTrue(kw.wahl_offen()); self.assertFalse(kw.verwerfen.isHidden())
      self.assertIn("noch nicht gestartet", kw.wahl_hinweis.text())
      ALC.kanaele[[x for x in ALC.kanaele if x != s][0]].kwidget.programm.setFocus()   # Klick im anderen Kanal
      for _ in range(4):
         kw.refresh(); pumpen(0.3)
      self.assertEqual(kw.programm.currentData(), p, "Auswahl ist zurückgesprungen / choice jumped back")
      self.assertEqual(k.Progr, geraet_vorher)                 # Gerät noch unverändert / device unchanged
      n_log = len(mitschnitt) if mitschnitt is not None else 0
      # Mac-App 0.9.2: die Kachel startet nur mit Akku / the tile starts only with a battery
      if not k.akku_nr:
         k.akku_nr = "B51-%d" % s; k.akku_anzeige = k.akku_nr
      kw.do_start()
      self.assertTrue(warte(lambda: k.KanStatus == KSTAT_AKTIV and not k.busy, 25), (s, k.KanStatus, k.busy, Meldungen.liste[-3:]))
      self.assertEqual(k.Progr, p)                              # zurückgelesen vom Gerät / read back from device
      self.assertFalse(kw.wahl_offen())
      self.assertTrue(kw.wahl_hinweis.isHidden())
      self.assertEqual(getattr(k, "_start_abweichung", None), [], Meldungen.abweichungen)
      if mitschnitt is not None:
         neu = mitschnitt[n_log:]
         return neu
      k.do_stop(); warte(lambda: k.KanStatus != KSTAT_AKTIV and not k.busy, 15)

   def test_alc7000(self):
      neu = self._ablauf(1, EMU["7000"].log)
      befehle = [b[:1] for b in neu]
      self.assertIn(b"F", befehle); self.assertIn(b"A", befehle)
      self.assertLess(befehle.index(b"F"), len(befehle) - 1 - befehle[::-1].index(b"A"))   # Programm vor Start
      f = [b for b in neu if b[:1] == b"F"][-1]
      self.assertEqual(f[2], ALC.kanaele[1].Progr)            # gesendet wird die Auswahl / the choice is sent
      k = ALC.kanaele[1]; k.do_stop(); warte(lambda: k.KanStatus != KSTAT_AKTIV and not k.busy, 15)

   def test_alc8500(self):
      self._ablauf(21)

   def test_mc3000(self):
      k = ALC.kanaele[31]
      warte(lambda: not k.busy, 10)
      ok = []
      k.kanal_programmieren(dict(AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.0, ILad=0.5, IEntl=0.3, Beschreibung=""),
                            lambda x: ok.append(x))
      self.assertTrue(warte(lambda: ok, 20) and ok[0], Meldungen.liste[-2:])
      self._ablauf(31)

   def test_alm(self):
      self._ablauf(41)

   def test_verwerfen(self):
      k = ALC.kanaele[22]; kw = k.kwidget
      warte(lambda: not k.busy, 10)
      i, p = anderes_programm(k)
      waehlen(k, i)
      kw.verwerfen.click(); pumpen(0.2)
      self.assertFalse(kw.wahl_offen()); self.assertEqual(kw.programm.currentData(), k.Progr)

   def test_geraet_aendert_programm(self):
      """Programm am Gerät selbst geändert, während eine Auswahl offen ist → deutlicher Hinweis, kein stilles
      Überschreiben. / program changed at the device while a choice is open → clear hint."""
      k = ALC.kanaele[2]; kw = k.kwidget
      warte(lambda: not k.busy and k.KanStatus != KSTAT_AKTIV, 10)
      i, p = anderes_programm(k)
      waehlen(k, i)
      am_geraet = [x for x in (PROG_TEST, PROG_ZYKLISCH) if x not in (p, k.Progr)][0]
      EMU["7000"].kan[1]["f"] = am_geraet                     # am Gerät umgestellt / changed at the device
      self.assertTrue(warte(lambda: not kw.wahl_offen(), 20))
      self.assertIn("Programm im Gerät ist jetzt", kw.wahl_hinweis.text())
      self.assertEqual(kw.programm.currentData(), am_geraet)
      self.assertFalse(kw.wahl_hinweis.isHidden())

   def test_vorpruefung_verhindert_falschen_start(self):
      k = ALC.kanaele[3]
      warte(lambda: not k.busy and k.KanStatus != KSTAT_AKTIV, 10)
      soll = PROG_ENTLADEN if k.Progr != PROG_ENTLADEN else PROG_LADEN
      n = len(EMU["7000"].log)
      Meldungen.liste.clear()
      co = k.alc7t.commobject
      alt = co.start_pruefen
      co.start_pruefen = lambda kanal: ""        # nur die neue Vorprüfung testen / test only the new pre-check
      try:
         k.do_start(soll_progr=soll)
         self.assertTrue(warte(lambda: not k.busy, 10))
      finally:
         co.start_pruefen = alt
      self.assertNotEqual(k.KanStatus, KSTAT_AKTIV)
      self.assertFalse([b for b in EMU["7000"].log[n:] if b[:1] == b"A"])   # nicht aktiviert / not activated
      self.assertTrue(any("nicht gestartet" in str(m) for m in Meldungen.liste), Meldungen.liste)

   def test_abweichung_nach_start(self):
      from pyalc7t import alckanal
      k = ALC.kanaele[23]
      warte(lambda: not k.busy and k.KanStatus != KSTAT_AKTIV, 10)
      gemeldet = []
      k._abweichung_melden = lambda liste: gemeldet.append(liste)
      co = k.alc7t.commobject
      alt = co.read_ILad
      co.read_ILad = lambda kanal: alt(kanal) + 0.25 if kanal == k.kanalnummer else alt(kanal)
      try:
         k.do_start()
         self.assertTrue(warte(lambda: gemeldet, 20))
      finally:
         co.read_ILad = alt
      self.assertIn("Ladestrom", gemeldet[0][0])
      self.assertEqual(alckanal.start_vergleich(dict(Progr=k.Progr, AKTyp=k.AKTyp, AnzZellen=k.AnzZellen,
                                                     CNenn=k.CNenn, ILad=k.ILad + 0.001, IEntl=k.IEntl), k), [])
      k.do_stop(); warte(lambda: k.KanStatus != KSTAT_AKTIV and not k.busy, 15)


if __name__ == "__main__":
   unittest.main()
