# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (B4, Windows-Test: Heap-Fehler 0xc0000374 kurz nach dem ersten Einschalten von HTTPS):
#   1. Belastungsprobe: HTTPS wiederholt ein- und ausschalten (Server stoppen und neu starten wie beim Speichern der
#      Schnittstellen), während mehrere Clients /ca.crt und /api/v1/status über http UND https abrufen und
#      zwischendurch „zertifikat/neu“ das Serverzertifikat im Betrieb austauscht. Geprüft: kein Hängen, jeder Stopp
#      in kurzer Zeit, keine übrig bleibenden Fäden, Abrufe gelingen auf beiden Wegen.
#   2. Speicherbereinigung im GUI-Faden: Kreise mit Qt-Objekten werden nie in einem fremden Faden abgebaut.
#   3. „zertifikat/neu“ tauscht den Kontext aus, statt ihn im Betrieb zu ändern.
#   Mehr Durchläufe: AKKU_STRESS=300. Eigenes HOME, offscreen, nur 127.0.0.1, freie Ports.
# 0.9.3 (B4): stress test toggling HTTPS while clients hammer http and https; GUI-thread garbage collection;
#   certificate renewal swaps the SSL context. More rounds: AKKU_STRESS=300. Own HOME, offscreen, loopback only.
import gc, json, os, ssl, sys, threading, time, unittest, urllib.error, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-093-stress-abcdef"
RUNDEN = int(os.environ.get("AKKU_STRESS", "30"))


def ca_kontext():
   """Client-Kontext, der nur die eigene CA kennt. / client context trusting only the own CA."""
   from pyalc7t import zertifikat
   k = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
   k.load_verify_locations(cadata=zertifikat.ca_pem())
   return k


def hole(url, daten=None, kontext=None, zeit=5, schl=TOKEN):
   """GET/POST → Status oder Fehlertext. / GET/POST → status or error text."""
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET")
   r.add_header("Authorization", "Bearer " + schl)
   try:
      with urllib.request.urlopen(r, timeout=zeit, context=kontext) as a:
         a.read()
         return a.status
   except urllib.error.HTTPError as x:
      return x.code
   except Exception as x:                    # während des Umschaltens erwartet / expected while switching
      return type(x).__name__


def verwalter():
   """Konto mit Verwalter „chef“ (für zertifikat/neu) und dessen Sitzungsschlüssel.
   account with administrator "chef" (for zertifikat/neu) and its session key."""
   import tempfile
   from pyalc7t import konto as K, httpdienst as H, zustand as Z
   k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
   k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
   an = K.AppAnmeldung(k)
   z = Z.Zustand(); z.setzen([], {})
   srv = H.Server(z, dict(port=0, token=TOKEN, heimnetz=False, benutzer=True), an)
   srv.starten()
   try:
      r = urllib.request.Request("http://127.0.0.1:%d/api/v1/anmelden" % srv.port_http(), method="POST",
                                 data=json.dumps(dict(benutzer="chef", passwort="chef-chef-chef")).encode())
      with urllib.request.urlopen(r, timeout=10) as a:
         schl = json.loads(a.read())["schluessel"]
   finally:
      srv.stoppen()
   return an, schl


class Belastung(unittest.TestCase):
   def test_https_umschalten_unter_last(self):
      from pyalc7t import httpdienst as H, zustand as Z, zertifikat
      zertifikat.sicherstellen()
      an, schl = verwalter()
      z = Z.Zustand(); z.setzen([], {})
      basis = threading.active_count()
      lage = {"http": 0, "https": 0}           # aktuelle Ports / current ports
      sperre = threading.Lock()
      ende = threading.Event()
      erg = {"http": 0, "https": 0, "neu": 0, "fehler": 0}

      def client(nr):
         """Abrufe in Schleife; nimmt immer die gerade gültigen Ports. / requests in a loop with current ports."""
         i = 0
         while not ende.is_set():
            i += 1
            with sperre:
               hp, sp = lage["http"], lage["https"]
            try:
               k = ca_kontext() if sp else None
            except Exception:
               k = None
            if hp:
               if hole("http://127.0.0.1:%d/%s" % (hp, "ca.crt" if i % 2 else "api/v1/status")) == 200:
                  erg["http"] += 1
            if sp and k is not None:
               if nr == 0 and i % 7 == 0:
                  if hole("https://127.0.0.1:%d/api/v1/zertifikat/neu" % sp, {"bestaetigt": True}, k, schl=schl) == 200:
                     erg["neu"] += 1
               elif hole("https://127.0.0.1:%d/%s" % (sp, "ca.crt" if i % 2 else "api/v1/status"), kontext=k) == 200:
                  erg["https"] += 1
            time.sleep(0.002)

      fäden = [threading.Thread(target=client, args=(n,), daemon=True) for n in range(4)]
      for f in fäden:
         f.start()
      langsam = 0.0
      try:
         for runde in range(RUNDEN):
            https = runde % 2 == 0
            cfg = dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, heimnetz=False,
                       https=https, https_port=0, benutzer=True)
            srv = H.Server(z, cfg, an)
            srv.starten()
            with sperre:
               lage.update(http=srv.port_http(), https=srv.port_https())
            time.sleep(0.15)
            t0 = time.monotonic()
            with sperre:
               lage.update(http=0, https=0)
            srv.stoppen()
            langsam = max(langsam, time.monotonic() - t0)
            self.assertIsNone(srv.httpd)
      finally:
         ende.set()
         for f in fäden:
            f.join(15)
      self.assertLess(langsam, 9.0, "Stoppen dauerte zu lange / stopping took too long")
      self.assertGreater(erg["http"], 0, erg)
      self.assertGreater(erg["https"], 0, erg)
      self.assertGreater(erg["neu"], 0, erg)
      time.sleep(0.5)
      self.assertLessEqual(threading.active_count(), basis + 1, [t.name for t in threading.enumerate()])

   def test_stoppen_wartet_auf_laufende_anfragen(self):
      """Eine laufende Anfrage ist nach stoppen() beendet oder höchstens 3 s später aufgegeben.
      a running request is finished after stoppen() (or given up after 3 s)."""
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, heimnetz=False, https=True, https_port=0))
      srv.starten()
      server = [srv.httpd, srv.httpd_tls]
      for _ in range(5):
         hole("http://127.0.0.1:%d/api/v1/status" % srv.port_http())
      srv.stoppen()
      for h in server:
         self.assertEqual(h.faeden_abwarten(0.1), 0)
      srv.stoppen()                              # zweimal stoppen schadet nicht / stopping twice is harmless


class Kontexttausch(unittest.TestCase):
   def test_zertifikat_neu_tauscht_kontext(self):
      from pyalc7t import httpdienst as H, zustand as Z, zertifikat
      zertifikat.sicherstellen()
      an, schl = verwalter()
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, heimnetz=False, https=True, https_port=0, benutzer=True), an)
      srv.starten()
      self.addCleanup(srv.stoppen)
      alt = srv.httpd_tls.kontext
      k = ca_kontext()
      self.assertEqual(hole("https://127.0.0.1:%d/api/v1/zertifikat/neu" % srv.port_https(), {"bestaetigt": True}, k,
                            schl=schl), 200)
      self.assertIsNot(srv.httpd_tls.kontext, alt)
      self.assertEqual(hole("https://127.0.0.1:%d/ca.crt" % srv.port_https(), kontext=k), 200)
      with open(H.__file__, encoding="utf-8") as f:
         q = f.read()
      self.assertNotIn("tls.kontext.load_cert_chain", q)


class Speicherbereinigung(unittest.TestCase):
   def test_kreise_nur_im_gui_faden_abgebaut(self):
      from PySide6 import QtCore, QtWidgets
      from pyalc7t import speicherbereinigung as SB
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      war_an = gc.isenabled()
      sb = SB.GuiSpeicherbereinigung(app, intervall_ms=20)
      self.addCleanup(lambda: (sb.beenden(), None if war_an else gc.disable()))
      self.assertFalse(gc.isenabled())
      wo = []

      class Kreis(object):
         def __init__(self):
            self.ich = self
            self.modell = QtCore.QStringListModel(["a", "b"])     # ohne Eltern / without parent

         def __del__(self):
            wo.append(threading.current_thread() is threading.main_thread())

      for _ in range(50):
         Kreis()

      def fremd():
         """Viel Speicher anfordern – früher hätte das die Bereinigung in diesem Faden ausgelöst.
         allocate a lot – formerly this would have triggered collection in this thread."""
         halten.append([{} for _ in range(5000)])        # überlebende Behälter erhöhen den Zähler / survivors
         for _ in range(20):
            Kreis()
      halten = []
      t = threading.Thread(target=fremd)
      t.start(); t.join()
      ende = time.monotonic() + 5
      while len(wo) < 70 and time.monotonic() < ende:
         app.processEvents()
         time.sleep(0.01)
         gc.get_count()
      self.assertEqual(len(wo), 70)
      self.assertTrue(all(wo), "Kreise in fremdem Faden abgebaut / cycles collected in a foreign thread")
      self.assertGreater(sb.laeufe, 0)

   def test_im_programmstart_eingebaut(self):
      with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "pyalc7t", "pyalc7tmain.py"),
                encoding="utf-8") as f:
         q = f.read()
      i = q.index("app = QtWidgets.QApplication(sys.argv)")
      self.assertLess(q.index("speicherbereinigung.einrichten(app)"), q.index("alc7t= cls_alc7t(args)"))
      self.assertGreater(q.index("speicherbereinigung.einrichten(app)"), i)


if __name__ == "__main__":
   unittest.main()
