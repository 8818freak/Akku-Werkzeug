# -*- coding: utf-8 -*-
# Mac-App 0.4.0 (Test): winziger MQTT-3.1.1-Broker nur auf 127.0.0.1 – QoS 0, retained, Last Will, + und #.
# tiny MQTT 3.1.1 broker on 127.0.0.1 only, for tests.
import socket, struct, threading
from pyalc7t import mqttdienst as M


def passt(filter_, topic):
   f, t = filter_.split("/"), topic.split("/")
   for i, x in enumerate(f):
      if x == "#":
         return True
      if i >= len(t) or (x != "+" and x != t[i]):
         return False
   return len(f) == len(t)


class Broker(object):
   def __init__(self, benutzer=None, passwort=None):
      self.s = socket.socket(); self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
      self.s.bind(("127.0.0.1", 0)); self.s.listen(8)
      self.port = self.s.getsockname()[1]
      self.retained = {}; self.verlauf = []; self.clients = []
      self.benutzer, self.passwort = benutzer, passwort
      self.lock = threading.Lock(); self.lauf = True
      # Mac-App 0.8.9: offene Verbindungen zählen, damit Tests auf das Abarbeiten warten können (statt Wettlauf)
      # count open connections so tests can wait until they are processed (instead of racing)
      self.offen = 0; self.ruhe = threading.Condition(self.lock)
      threading.Thread(target=self._annehmen, daemon=True).start()

   def _annehmen(self):
      while self.lauf:
         try:
            c, _ = self.s.accept()
         except OSError:
            return
         with self.lock:
            self.offen += 1
         threading.Thread(target=self._client, args=(c,), daemon=True).start()

   def verteilen(self, topic, nutz, retain):
      with self.lock:
         self.verlauf.append((topic, bytes(nutz), retain))
         if retain:
            if nutz:
               self.retained[topic] = bytes(nutz)
            else:
               self.retained.pop(topic, None)
         ziele = list(self.clients)
      for c, filter_ in ziele:
         if any(passt(f, topic) for f in filter_):
            try:
               c.sendall(M.publish_paket(topic, nutz, False))
            except OSError:
               pass

   def senden(self, topic, nutz, retain=False):
      """Als „anderer Client“ veröffentlichen; retain=True schickt wie ein Broker ein gespeichertes Telegramm.
      publish as another client; retain=True delivers like a stored message."""
      n = nutz.encode() if isinstance(nutz, str) else nutz
      if retain:
         with self.lock:
            ziele = list(self.clients)
         for c, filter_ in ziele:
            if any(passt(f, topic) for f in filter_):
               c.sendall(M.publish_paket(topic, n, True))
         return
      self.verteilen(topic, n, False)

   def wert(self, topic):
      with self.lock:
         v = self.retained.get(topic)
      return None if v is None else v.decode()

   def _client(self, c):
      will, sauber, filter_ = None, False, []
      eintrag = (c, filter_)
      try:
         while True:
            p = M.lese_paket(c)
            if p is None:
               break
            typ, flags, r = p
            if typ == 1:
               lp = struct.unpack("!H", r[:2])[0]; pos = 2 + lp + 1
               fl = r[pos]; pos += 3

               def lies(pos):
                  n = struct.unpack("!H", r[pos:pos + 2])[0]
                  return r[pos + 2:pos + 2 + n], pos + 2 + n
               cid, pos = lies(pos)
               if fl & 0x04:
                  wt, pos = lies(pos); wn, pos = lies(pos); will = (wt.decode(), wn, bool(fl & 0x20))
               u = pw = b""
               if fl & 0x80:
                  u, pos = lies(pos)
               if fl & 0x40:
                  pw, pos = lies(pos)
               if self.benutzer is not None and (u.decode() != self.benutzer or pw.decode() != self.passwort):
                  c.sendall(bytes([0x20, 2, 0, 4])); break
               c.sendall(bytes([0x20, 2, 0, 0]))
               with self.lock:
                  self.clients.append(eintrag)
            elif typ == 3:
               t, n, ret, q, pid = M.publish_zerlegen(flags, r)
               self.verteilen(t, n, ret)
            elif typ == 8:
               pid = r[:2]; pos = 2; neu = []
               while pos < len(r):
                  n = struct.unpack("!H", r[pos:pos + 2])[0]; neu.append(r[pos + 2:pos + 2 + n].decode()); pos += 3 + n
               filter_.extend(neu)
               c.sendall(bytes([0x90, 2 + len(neu)]) + pid + b"\x00" * len(neu))
               with self.lock:
                  ret = [(t, v) for t, v in self.retained.items() if any(passt(f, t) for f in neu)]
               for t, v in ret:
                  c.sendall(M.publish_paket(t, v, True))
            elif typ == 12:
               c.sendall(bytes([0xD0, 0]))
            elif typ == 14:
               sauber = True; break
      except OSError:
         pass
      with self.lock:
         if eintrag in self.clients:
            self.clients.remove(eintrag)
      c.close()
      if will and not sauber:
         self.verteilen(will[0], will[1], will[2])
      with self.lock:
         self.offen -= 1
         self.ruhe.notify_all()

   def getrennt(self, frist=8.0):
      """Wartet, bis alle Verbindungen fertig abgearbeitet sind (inkl. letzter Telegramme/Last Will).
      waits until every connection has been fully processed (incl. final messages / last will)."""
      with self.lock:
         return self.ruhe.wait_for(lambda: self.offen == 0, frist)

   def stoppen(self):
      self.lauf = False
      self.s.close()
