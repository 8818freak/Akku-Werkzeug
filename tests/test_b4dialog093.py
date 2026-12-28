# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (B4, vierter Windows-Test: Absturz 0xc0000374 nach „Speichern“ mit HTTP an und danach „Schließen“
# des Schnittstellenfensters, zehn von zehn Fällen):
#   1. Die Adreßgruppe hat eine feste Anordnung: Aktualisieren setzt nur Texte und blendet Zeilen aus, löscht oder
#      hängt nie Widgets um (kein setParent(None)/deleteLater, keine Lambdas mit self je Zeile).
#   2. „Speichern“ startet den Webserver und zeigt das Ergebnis NICHT blockierend; „Schließen“ schließt die Meldung,
#      trennt die Knöpfe und baut das Fenster ab; der Server antwortet weiter.
#   3. Nachstellung wie auf Windows in einem eigenen Prozeß mit PYTHONMALLOC=debug, -X dev und faulthandler (mehr
#      Runden: AKKU_STRESS=50); keine Qt-Warnung über fremde Fäden.
#   4. Absturzprotokoll: faulthandler schreibt bei einem harten Absturz die Stapel aller Fäden in die Datei.
# 0.9.3 (B4, fourth Windows test: crash after "Save" with HTTP on and then "Close" of the interfaces window):
#   fixed address layout, non-blocking result message, cleanup on close, repro in a separate process with debug
#   malloc, crash log via faulthandler. Own HOME, offscreen, loopback only, free ports.
import os, socket, subprocess, sys, textwrap, unittest, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

RUNDEN = int(os.environ.get("AKKU_STRESS", "10"))


def freier_port():
   """Freier Port auf 127.0.0.1. / free port on loopback."""
   s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
   return p


def app():
   from PySide6 import QtWidgets
   return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def warten(sek):
   import time
   from PySide6 import QtWidgets
   t = time.time() + sek
   while time.time() < t:
      QtWidgets.QApplication.processEvents(); time.sleep(0.01)


class Alc(object):
   """Programmfenster-Ersatz ohne Geräte. / window stand-in without devices."""
   geraete = []
   kanaele = {}


class B4_Dialog(unittest.TestCase):
   def test_feste_adressgruppe(self):
      """Aktualisieren löscht keine Widgets; Knöpfe bleiben dieselben Objekte. / no widgets deleted on update."""
      from PySide6 import QtGui, QtWidgets
      import shiboken6
      from pyalc7t import schnittstellendialog as SD
      app()

      class Schn(object):
         verwaltung = None
         def text(self): return "aus"
         def starten(self, c): return []
      a = Alc(); a.schnittstellen = Schn()
      geoeffnet = []
      alt = QtGui.QDesktopServices.openUrl
      QtGui.QDesktopServices.openUrl = staticmethod(lambda u: geoeffnet.append(u.toString()))
      self.addCleanup(lambda: setattr(QtGui.QDesktopServices, "openUrl", staticmethod(alt)))
      d = SD.SchnittstellenDialog(a)
      d.cfg["http"].update(an=True, heimnetz=True, port=8657)
      d._adressen_zeigen(["192.168.1.2", "192.168.1.3", "mac.local"])
      knoepfe = d.adr_gruppe.findChildren(QtWidgets.QPushButton)
      self.assertEqual(len(d.adressknoepfe("adr_oeffnen")), 4)
      vorher = [id(k) for k in knoepfe]
      for adr in (["192.168.1.2"], [], ["10.0.0.1", "10.0.0.2", "a.local"], ["192.168.1.9"]):
         d._adressen_zeigen(adr)
         warten(0.05)
         self.assertTrue(all(shiboken6.isValid(k) for k in knoepfe))
      nachher = d.adr_gruppe.findChildren(QtWidgets.QPushButton)
      self.assertEqual(len(nachher), len(knoepfe))               # nichts dazu, nichts weg / nothing added or removed
      self.assertEqual(sorted(id(k) for k in nachher), sorted(vorher))
      self.assertEqual(d.adressen, ["http://192.168.1.9:8657/", "http://127.0.0.1:8657/"])
      self.assertEqual(len(d.adressknoepfe("adr_kopieren")), 2)
      versteckt = [z for z in d._adr_zeilen[2:]]
      self.assertTrue(all(w.isHidden() for z in versteckt for w in z))
      d.adressknoepfe("adr_oeffnen")[0].click()
      self.assertEqual(geoeffnet, ["http://192.168.1.9:8657/"])
      d.adressknoepfe("adr_kopieren")[1].click()
      self.assertEqual(QtWidgets.QApplication.clipboard().text(), "http://127.0.0.1:8657/")
      # ausgeblendete Zeile tut nichts / hidden row does nothing
      d._adr_oeffnen_nr(3)
      self.assertEqual(len(geoeffnet), 1)
      d.close()

   def test_quelltext_ohne_umhaengen(self):
      """_adressen_zeigen nutzt weder setParent(None) noch deleteLater. / no re-parenting in the update."""
      import inspect
      from pyalc7t import schnittstellendialog as SD
      q = inspect.getsource(SD.SchnittstellenDialog._adressen_zeigen)
      code = "\n".join(z.split("#")[0] for z in q.splitlines() if not z.strip().startswith(("\"", "0.9.3", "kopplung")))
      self.assertNotIn("deleteLater()", code)
      self.assertNotIn("setParent(None)", code)
      self.assertNotIn("lambda", code)

   def test_speichern_schliessen_mit_server(self):
      """Speichern startet HTTP, Meldung blockiert nicht, Schließen räumt auf, Server läuft weiter.
      save starts HTTP, message is non-blocking, close cleans up, server keeps running."""
      from PySide6 import QtCore, QtWidgets
      import shiboken6
      from pyalc7t import schnittstellendialog as SD, fenster, schnittstellen as S
      app()
      a = Alc(); a.ui = QtWidgets.QMainWindow()
      a.schnittstellen = SD.Anbindung(a)
      self.addCleanup(a.schnittstellen.stoppen)
      port = freier_port()
      d = fenster.zeigen("schnittstellen_b4", lambda: SD.SchnittstellenDialog(a, a.ui))
      d.einw.setChecked(True); d.h_an.setChecked(True); d.h_port.setValue(port)
      d.speichern()                                   # kehrt ohne exec() zurück / returns without exec()
      m = d.findChild(QtWidgets.QMessageBox, "schnittstellen_meldung")
      self.assertIsNotNone(m)
      self.assertIn("HTTP:", m.text())
      self.assertTrue(m.testAttribute(QtCore.Qt.WA_DeleteOnClose))
      self.assertTrue(a.schnittstellen.verwaltung and a.schnittstellen.verwaltung.http)
      knoepfe = d.adressknoepfe("adr_kopieren")
      self.assertTrue(knoepfe)
      d.reject()
      self.assertTrue(d._zu)
      warten(0.3)
      self.assertFalse(shiboken6.isValid(d))          # Fenster abgebaut (WA_DeleteOnClose) / window destroyed
      self.assertFalse(shiboken6.isValid(m))
      with urllib.request.urlopen("http://127.0.0.1:%d/texte.json" % port, timeout=5) as r:
         self.assertEqual(r.status, 200)
      self.assertNotIn("schnittstellen_b4", dict(fenster.offen()))
      c = S.laden(); c["http"]["an"] = False; S.speichern(c)

   def test_trennen_beim_schliessen(self):
      """Nach done() rufen die Adreßknöpfe nichts mehr auf. / after done() the address buttons call nothing."""
      from PySide6 import QtGui
      from pyalc7t import schnittstellendialog as SD
      app()

      class Schn(object):
         verwaltung = None
         def text(self): return "aus"
         def starten(self, c): return []
      a = Alc(); a.schnittstellen = Schn()
      geoeffnet = []
      alt = QtGui.QDesktopServices.openUrl
      QtGui.QDesktopServices.openUrl = staticmethod(lambda u: geoeffnet.append(u.toString()))
      self.addCleanup(lambda: setattr(QtGui.QDesktopServices, "openUrl", staticmethod(alt)))
      d = SD.SchnittstellenDialog(a)
      knopf = d.adressknoepfe("adr_oeffnen")[0]
      d.done(0)
      knopf.click()
      self.assertEqual(geoeffnet, [])
      d.deleteLater()


NACHSTELLUNG = textwrap.dedent(r'''
   import faulthandler, os, sys, threading, time, urllib.request
   faulthandler.enable()
   sys.path.insert(0, sys.argv[1])
   from PySide6 import QtCore, QtWidgets
   app = QtWidgets.QApplication([])
   from pyalc7t import speicherbereinigung, schnittstellendialog as SD, fenster, schnittstellen as S
   speicherbereinigung.einrichten(app)
   meldungen = []
   QtCore.qInstallMessageHandler(lambda t, c, m: meldungen.append(m))
   class Alc(object):
      geraete = []; kanaele = {}
   alc = Alc(); alc.ui = QtWidgets.QMainWindow()
   alc.schnittstellen = SD.Anbindung(alc)
   PORT, N = int(sys.argv[2]), int(sys.argv[3])
   stopp = threading.Event()
   def last():
      while not stopp.is_set():
         try:
            urllib.request.urlopen("http://127.0.0.1:%d/texte.json" % PORT, timeout=2).read()
         except Exception:
            pass
         time.sleep(0.05)
   threading.Thread(target=last, daemon=True).start()
   def warten(sek):
      t = time.time() + sek
      while time.time() < t:
         app.processEvents(); time.sleep(0.01)
   gestartet = 0
   for r in range(N):
      d = fenster.zeigen("schnittstellen", lambda: SD.SchnittstellenDialog(alc, alc.ui))
      d.einw.setChecked(True); d.h_an.setChecked(True); d.h_port.setValue(PORT)
      d.h_https.setChecked(bool(r % 2))
      d.speichern()
      gestartet += bool(alc.schnittstellen.verwaltung and alc.schnittstellen.verwaltung.http)
      warten(0.2)
      d.reject()
      warten(0.6)
      c = S.laden(); c["http"]["an"] = False; S.speichern(c)
      alc.schnittstellen.stoppen()
   stopp.set()
   alc.schnittstellen.stoppen()
   faeden = [m for m in meldungen if "thread" in m.lower() or "Faden" in m]
   print("ERGEBNIS", N, gestartet, len(faeden))
   for m in faeden:
      print("WARNUNG", m)
''')


class B4_Nachstellung(unittest.TestCase):
   def test_nachstellung_debug_malloc(self):
      """Ablauf wie auf Windows, RUNDEN-mal, mit PYTHONMALLOC=debug und -X dev. / repro with debug malloc."""
      import tempfile
      heim = tempfile.mkdtemp(prefix="b4heim", dir=os.environ["HOME"])
      skript = os.path.join(heim, "nachstellung.py")
      with open(skript, "w", encoding="utf-8") as f:
         f.write(NACHSTELLUNG)
      env = dict(os.environ, HOME=heim, PYTHONMALLOC="debug", QT_QPA_PLATFORM="offscreen")
      p = subprocess.run([sys.executable, "-X", "dev", skript, os.path.abspath(SRC), str(freier_port()), str(RUNDEN)],
                         env=env, capture_output=True, text=True, timeout=60 + RUNDEN * 10)
      self.assertEqual(p.returncode, 0, p.stdout[-2000:] + p.stderr[-4000:])
      zeile = [z for z in p.stdout.splitlines() if z.startswith("ERGEBNIS")]
      self.assertTrue(zeile, p.stdout + p.stderr[-2000:])
      _, n, gestartet, faeden = zeile[0].split()
      self.assertEqual(int(gestartet), RUNDEN)        # Server lief jedes Mal / server ran every time
      self.assertEqual(int(faeden), 0, p.stdout)


class B4_Absturzprotokoll(unittest.TestCase):
   def test_absturz_schreibt_stapel(self):
      """Harter Absturz → Datei mit „Fatal Python error“ und Fadenstapeln. / hard crash → file with stacks."""
      import tempfile
      ordner = tempfile.mkdtemp(prefix="b4log", dir=os.environ["HOME"])
      code = ("import sys, threading, time; sys.path.insert(0, %r)\n"
              "from pyalc7t import speicherbereinigung as SB\n"
              "print(SB.absturzprotokoll_einrichten(%r), flush=True)\n"
              "threading.Thread(target=time.sleep, args=(30,), daemon=True).start()\n"
              "import faulthandler; faulthandler._sigsegv()\n") % (os.path.abspath(SRC), ordner)
      p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         env=dict(os.environ, AKKUWERKZEUG_OHNE_QT="1"))
      self.assertNotEqual(p.returncode, 0)
      from pyalc7t import speicherbereinigung as SB
      pfad = os.path.join(ordner, SB.ABSTURZ_DATEI)
      self.assertEqual(p.stdout.strip(), pfad)
      # 0.9.3 (fünfter Test): erst der nächste Start übernimmt die Sitzungsdatei / the next start takes the run file
      p2 = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n"
                           "from pyalc7t import speicherbereinigung as SB\n"
                           "SB.absturzprotokoll_einrichten(%r)\n" % (os.path.abspath(SRC), ordner)],
                          capture_output=True, text=True, timeout=60, env=dict(os.environ, AKKUWERKZEUG_OHNE_QT="1"))
      self.assertEqual(p2.returncode, 0, p2.stderr)
      self.assertEqual([n for n in os.listdir(ordner) if n.endswith(SB.LAUF_ENDUNG)], [])
      with open(pfad, encoding="utf-8") as f:
         inhalt = f.read()
      self.assertIn("Fatal Python error", inhalt)
      self.assertGreaterEqual(inhalt.count("hread 0x"), 2)   # alle Fäden / all threads

   def test_im_programmstart(self):
      """pyalc7tmain richtet das Absturzprotokoll gleich nach der Speicherbereinigung ein. / set up at start."""
      with open(os.path.join(SRC, "pyalc7t", "pyalc7tmain.py"), encoding="utf-8") as f:
         q = f.read()
      self.assertIn("speicherbereinigung.absturzprotokoll_einrichten()", q)
      self.assertLess(q.index("speicherbereinigung.einrichten(app)"),
                      q.index("speicherbereinigung.absturzprotokoll_einrichten()"))


if __name__ == "__main__":
   unittest.main()
