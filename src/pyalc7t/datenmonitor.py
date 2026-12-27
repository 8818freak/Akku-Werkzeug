# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Datenmonitor ohne Qt – Mitschnitt der Gerätekommunikation (Rohdaten mit tx/rx-Hex) als Ringpuffer
# und Senden NUR aus der Positivliste der Lesebefehle des Treibers. Freie Bytes werden nie gesendet; Schreibbefehle,
# MC3000 USB 0x88 (Firmware-Update) und BLE 0x66 (Kalibrierung löschen) bleiben immer gesperrt (der MC3000-Treiber
# sperrt sie zusätzlich selbst).
# Mac app 0.8.0: data monitor without Qt – ring buffer of the device traffic and sending ONLY from the driver's
# allow list of read commands. Free bytes are never sent; write commands, MC3000 0x88/0x66 are always blocked.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import collections
import threading

# Positivliste: Name → (Beschreibung, braucht Kanal) / allow list: name → (description, needs channel)
LESEBEFEHLE = collections.OrderedDict((
   ("read_ident", ("Gerätekennung lesen", False)),
   ("read_version", ("Firmwarestand lesen", False)),
   ("read_KanStatus", ("Kanalstatus lesen", True)),
   ("read_AkStatus", ("Akkustatus lesen", True)),
   ("read_Mess", ("Meßwerte lesen (U, I, C)", True)),
   ("read_Progr", ("Programm lesen", True)),
   ("read_AKTyp", ("Akkutyp lesen", True)),
   ("read_AnzZellen", ("Zellenzahl lesen", True)),
   ("read_CNenn", ("Nennkapazität lesen", True)),
   ("read_ILad", ("Ladestrom lesen", True)),
   ("read_IEntl", ("Entladestrom lesen", True)),
   ("read_IRichtg", ("Stromrichtung lesen", True)),
))
# niemals – auch nicht per Freigabe / never, not even by explicit release
GESPERRT_TEILE = ("write", "schreib", "start", "stop", "firmware", "update", "kalib", "reset", "werks", "aktivier",
                  "loesch", "lösch", "set_", "senden", "roh")


def erlaubt(name):
   """True nur für Namen der Positivliste, die kein gesperrtes Wortteil enthalten. / allow-list check."""
   n = str(name or "")
   return n in LESEBEFEHLE and not any(t in n.lower() for t in GESPERRT_TEILE)


def befehle(treiber):
   """[(name, text, braucht_kanal)] der Lesebefehle, die dieser Treiber hat. / read commands this driver offers."""
   return [(n, t, k) for n, (t, k) in LESEBEFEHLE.items() if erlaubt(n) and callable(getattr(treiber, n, None))]


def ausfuehren(treiber, name, kanal=None):
   """Einen Lesebefehl ausführen (im Gerätefaden aufrufen!). Liefert (ok, text). / run one read command."""
   if not erlaubt(name):
      return False, "%s ist nicht freigegeben (nur Lesebefehle der Positivliste)" % name
   fn = getattr(treiber, name, None)
   if not callable(fn):
      return False, "%s gibt es bei diesem Treiber nicht" % name
   try:
      erg = fn(int(kanal)) if LESEBEFEHLE[name][1] else fn()
   except Exception as e:
      return False, "%s: %s" % (name, e)
   return True, "%s%s → %r" % (name, (" K%d" % int(kanal)) if LESEBEFEHLE[name][1] else "", erg)


class Mitschnitt(object):
   """Ringpuffer der Rohdatenzeilen (alcrs232.MITHOERER). / ring buffer of raw lines."""

   def __init__(self, groesse=5000):
      """Legt den Puffer mit fester Größe an (ältere Zeilen fallen heraus). / creates the buffer with a fixed size (old lines drop out)."""
      self.zeilen = collections.deque(maxlen=groesse)
      self.lock = threading.Lock()
      self.zaehler = 0
      self.angehalten = False
      self.rueckruf = None              # fn(zeile) – z. B. Qt-Signal / e.g. Qt signal

   def starten(self):
      """Hängt sich als Mithörer an die serielle Schnittstelle. / attaches as a listener to the serial port."""
      from . import alcrs232
      if self._neu not in alcrs232.MITHOERER:
         alcrs232.MITHOERER.append(self._neu)

   def stoppen(self):
      """Meldet den Mithörer wieder ab (auch wenn er nicht angemeldet war). / removes the listener again (also if it was not attached)."""
      from . import alcrs232
      try:
         alcrs232.MITHOERER.remove(self._neu)
      except ValueError:
         pass

   def _neu(self, zeile):
      """Nimmt eine Zeile auf (nicht im Haltezustand) und meldet sie weiter. / stores a line (unless paused) and passes it on."""
      if self.angehalten:
         return
      with self.lock:
         self.zeilen.append(zeile)
         self.zaehler += 1
      if self.rueckruf:
         self.rueckruf(zeile)

   def eintrag(self, zeile):
      """Eigene Zeile (z. B. Ergebnis eines Lesebefehls). / own line."""
      self._neu(zeile)

   def text(self, filter_text=""):
      """Liefert den Puffer als Text, auf Wunsch nur Zeilen mit dem Filterwort. / returns the buffer as text, optionally only lines with the filter word."""
      with self.lock:
         z = list(self.zeilen)
      f = filter_text.lower().strip()
      return "\n".join(x for x in z if not f or f in x.lower())
