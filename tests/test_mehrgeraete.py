# -*- coding: utf-8 -*-
# Oberflächentest: App mit zwei emulierten Ladegeräten (ALC 7000 + ALC 8500-2) an Pseudo-Terminals.
# GUI test: app with two emulated chargers on pseudo terminals. Never a real port.
import os, sys, unittest, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class Mehrgeraete(unittest.TestCase):
   def test_zwei_geraete(self):
      from PySide6 import QtWidgets, QtCore
      from pyalc7t import emulator as E
      from pyalc7t.alccore import CONFIG_VERSION, VERSION, AKKU_TYP_NIMH, PROG_ENTLADEN_LADEN, KSTAT_AKTIV
      work = os.path.join(os.environ["HOME"], "mehrgeraete_work")
      shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
      p7, _ = E.pty_starten(E.Alc7000Emulator(zeitraffer=600), verzoegerung=0.005)
      p8, _ = E.pty_starten(E.Alc8xxxEmulator(zeitraffer=600), verzoegerung=0.005)
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      for k, v in (("workdir", work), ("position", [60, 60]), ("version", VERSION), ("delay", 0),
                   ("geraete", [dict(modell="alc7000", port=p7, name=""), dict(modell="alc8500-2", port=p8, name="Werkbank")])):
         ALCCONFIG.put("pyalc7t", k, v)
      ALCCONFIG.save()
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
      meldungen = []
      for n in ("critical", "warning", "information"):
         setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, n=n, **k: meldungen.append((n, a[1:3]))))
      from pyalc7t.pyalc7tmain import cls_alc7t

      class A: instance = ""
      alc = cls_alc7t(A())
      erg = {}

      def schritt1():
         erg["geraete"] = [(g.name, g.kennung) for g in alc.geraete]
         erg["schluessel"] = sorted(alc.kanaele)
         erg["menues"] = [a.text() for a in alc.ui.menubar.actions()]
         k = alc.kanaele[21]
         k.kanal_programmieren(dict(AKTyp=AKKU_TYP_NIMH, AnzZellen=4, CNenn=2.0, ILad=1.0, IEntl=0.5, Beschreibung=""),
            lambda ok: k.do_config_program(PROG_ENTLADEN_LADEN, lambda ok2: k.do_start(lambda ok3: erg.__setitem__("start", ok3))))

      def schritt2():
         k = alc.kanaele[21]
         erg["aktiv"] = k.KanStatus == KSTAT_AKTIV and k.Aufz
         erg["dateien"] = sorted(os.listdir(work))
         alc.do_Exit()
      QtCore.QTimer.singleShot(5000, schritt1)
      QtCore.QTimer.singleShot(13000, schritt2)
      app.exec()
      self.assertEqual(erg["geraete"], [("ALC 7000 Expert", "ALC7000"), ("Werkbank", "ALC 8500-2 Expert")])
      self.assertEqual(erg["schluessel"], [1, 2, 3, 4, 21, 22, 23, 24])
      self.assertIn("Werkbank", erg["menues"]); self.assertIn("ALC 7000 Expert", erg["menues"])
      self.assertTrue(erg.get("start"), meldungen)
      self.assertTrue(erg["aktiv"])
      self.assertIn("0_kanal21.amw", erg["dateien"])
      kopf = open(os.path.join(work, "0_kanal21.amw"), encoding="utf-8").read()
      self.assertIn("# Gerät: 2 Werkbank", kopf)
      self.assertIn("# Temperatur:", kopf)
      self.assertFalse([m for m in meldungen if m[0] == "critical"], meldungen)


if __name__ == "__main__":
   unittest.main()
