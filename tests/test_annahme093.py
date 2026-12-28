# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (Annahme): Der Webserver nimmt immer neue Verbindungen an, egal was einzelne Gegenüber tun:
#   - viele Verbindungen, die nichts schicken (hängender Handschlag / hängende Anfragezeile), auf http und https;
#   - halbe Kopfzeilen; Klartext-http auf den https-Port und TLS auf den http-Port;
#   - viele gleichzeitige Abrufe über http und https;
#   - hängende Verbindungen werden nach der Zeitgrenze vom Server geschlossen; stoppen() bleibt kurz.
#   Eigenes HOME, offscreen, nur 127.0.0.1, freie Ports, keine Geräte.
# 0.9.3 (accept): the web server keeps accepting new connections whatever single peers do (silent connections,
#   half headers, http on the https port and vice versa, many concurrent clients); stalled connections are closed
#   after the time limit; stoppen() stays short. Own HOME, offscreen, loopback only, free ports, no devices.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, socket, ssl, sys, threading, time, unittest, urllib.error, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-093-annahme-abcdef"


def ca_kontext():
   """Client-Kontext, der nur die eigene CA kennt. / client context trusting only the own CA."""
   from pyalc7t import zertifikat
   k = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
   k.load_verify_locations(cadata=zertifikat.ca_pem())
   return k


def hole(url, kontext=None, zeit=5):
   """GET → Status oder Name des Fehlers. / GET → status or error name."""
   r = urllib.request.Request(url)
   r.add_header("Authorization", "Bearer " + TOKEN)
   try:
      with urllib.request.urlopen(r, timeout=zeit, context=kontext) as a:
         a.read()
         return a.status
   except urllib.error.HTTPError as x:
      return x.code
   except Exception as x:
      return type(x).__name__


class Annahme(unittest.TestCase):
   """Die Annahme neuer Verbindungen bleibt frei, auch wenn einzelne Gegenüber hängen.
   accepting new connections stays free, also when single peers are stalled."""

   @classmethod
   def setUpClass(cls):
      """Startet einen Server mit http und https auf freien Ports, die Zeitgrenzen sind kurz.
      starts a server with http and https on free ports, the time limits are short."""
      from pyalc7t import httpdienst as H, zustand as Z, zertifikat
      zertifikat.sicherstellen()
      cls.H = H
      cls.alt = (H.ZEIT_HANDSCHLAG, H.ZEIT_LESEN)
      H.ZEIT_HANDSCHLAG, H.ZEIT_LESEN = 2.0, 2.0          # kurz für den Test / short for the test
      z = Z.Zustand(); z.setzen([], {})
      cls.srv = H.Server(z, dict(port=0, https=True, https_port=0, token=TOKEN, heimnetz=False))
      cls.srv.starten()
      cls.ph, cls.ps = cls.srv.port_http(), cls.srv.port_https()
      cls.k = ca_kontext()

   @classmethod
   def tearDownClass(cls):
      """Stoppt den Server; das muß auch mit hängenden Gegenübern schnell gehen.
      stops the server; it must be quick also with stalled peers."""
      t0 = time.monotonic()
      cls.srv.stoppen()
      cls.H.ZEIT_HANDSCHLAG, cls.H.ZEIT_LESEN = cls.alt
      assert time.monotonic() - t0 < 12, "stoppen() zu langsam / too slow"

   def http(self, pfad="/api/v1/info"):
      """GET über http. / GET via http."""
      return hole("http://127.0.0.1:%d%s" % (self.ph, pfad))

   def https(self, pfad="/api/v1/info"):
      """GET über https (eigene CA). / GET via https (own CA)."""
      return hole("https://localhost:%d%s" % (self.ps, pfad), self.k)

   def test_1_stumme_verbindungen(self):
      """40 stumme Verbindungen je Port blockieren niemanden; sie werden nach der Zeitgrenze geschlossen.
      40 silent connections per port block nobody; they are closed after the time limit."""
      stumm = [socket.create_connection(("127.0.0.1", p)) for p in (self.ph, self.ps) for _ in range(40)]
      try:
         t0 = time.monotonic()
         for _ in range(5):
            self.assertEqual(self.http(), 200)
            self.assertEqual(self.https(), 200)
         self.assertLess(time.monotonic() - t0, 5.0)
         # Server schließt sie: recv liefert b"" (bzw. Reset) innerhalb von Zeitgrenze + Spielraum
         for s in stumm:
            s.settimeout(8)
            try:
               self.assertEqual(s.recv(10), b"")
            except ConnectionResetError:
               pass
      finally:
         for s in stumm:
            s.close()

   def test_2_halbe_kopfzeilen(self):
      """Halb geschickte Anfrage (auch innerhalb von TLS) hält die Annahme nicht auf.
      a half-sent request (also inside TLS) does not hold up accepting."""
      a = socket.create_connection(("127.0.0.1", self.ph))
      a.sendall(b"GET /api/v1/info HTTP/1.1\r\nHost: x\r\n")
      roh = socket.create_connection(("127.0.0.1", self.ps))
      b = self.k.wrap_socket(roh, server_hostname="localhost")
      b.sendall(b"GET /api/v1/info HTTP/1.1\r\n")
      try:
         self.assertEqual(self.http(), 200)
         self.assertEqual(self.https(), 200)
      finally:
         a.close(); b.close()

   def test_3_falsches_protokoll(self):
      """http auf den https-Port und TLS auf den http-Port: schnell beendet, Server läuft weiter.
      http on the https port and TLS on the http port: ended quickly, server keeps running."""
      for _ in range(10):
         self.assertNotEqual(hole("http://127.0.0.1:%d/api/v1/info" % self.ps, zeit=6), 200)
         x = hole("https://localhost:%d/api/v1/info" % self.ph, self.k, zeit=6)
         self.assertNotEqual(x, 200)
         self.assertNotEqual(x, "TimeoutError")
      self.assertEqual(self.http(), 200)
      self.assertEqual(self.https(), 200)

   def test_4_viele_gleichzeitig(self):
      """200 gleichzeitige Abrufe (http und https gemischt, dazu stumme Verbindungen) gelingen alle.
      200 concurrent requests (http and https mixed, plus silent connections) all succeed."""
      stumm = [socket.create_connection(("127.0.0.1", self.ps)) for _ in range(20)]
      erg = []
      sperre = threading.Lock()

      def los(i):
         """Ein Abruf: gerade Nummer über http, sonst über https.
         one request: an even number via http, otherwise via https."""
         r = self.https("/texte.json") if i % 2 else self.http("/texte.json")
         with sperre:
            erg.append(r)
      try:
         f = [threading.Thread(target=los, args=(i,)) for i in range(200)]
         [t.start() for t in f]
         [t.join(30) for t in f]
      finally:
         for s in stumm:
            s.close()
      self.assertEqual(len(erg), 200)
      self.assertEqual(erg.count(200), 200, {x: erg.count(x) for x in set(erg)})

   def test_5_einstellungen(self):
      """Warteschlange groß, accept mit Zeitgrenze, Handler mit Zeitgrenze. / queue, accept and handler limits."""
      for h in (self.srv.httpd, self.srv.httpd_tls):
         self.assertEqual(h.request_queue_size, self.H.WARTESCHLANGE)
         self.assertEqual(h.socket.gettimeout(), self.H.ZEIT_ANNAHME)


if __name__ == "__main__":
   unittest.main()
