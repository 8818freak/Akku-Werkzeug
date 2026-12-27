# -*- coding: utf-8 -*-
# Mac-App 3.0: Geräte-Emulatoren für Tests (ALC 7000 und ALC-8xxx-Familie)
# Mac app 3.0: device emulators for tests (ALC 7000 and ALC 8xxx family)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Zwei Betriebsarten / two modes:
#  1. im Prozeß: FakeSeriell(emulator) verhält sich wie ein pyserial-Objekt (read/write …)
#     in-process: FakeSeriell(emulator) behaves like a pyserial object
#  2. als Pseudo-Terminal für die ganze App / as pseudo terminal for the whole app:
#       python -m pyalc7t.emulator alc8500-2 /pfad/zur/tty-datei [zeitraffer]
#     schreibt den Gerätenamen (/dev/ttysNNN) in die Datei; in der App als Schnittstelle eintragen.
#     writes the device name to the file; enter it as port in the app.
# Es wird NIE eine echte Schnittstelle geöffnet. / A real port is NEVER opened.
#
import time
import threading

STX, ETX, ENQ = 0x02, 0x03, 0x05


def _enc(nutz):
   """Nutzdaten in einen STX…ETX-Rahmen packen; STX/ETX/ENQ im Inhalt werden als ENQ + (Byte+0x10) maskiert.
   EN: packs the payload into an STX…ETX frame; STX/ETX/ENQ inside are escaped as ENQ + (byte+0x10)."""
   r = bytearray([STX])
   for b in nutz:
      r += bytes([ENQ, b + 0x10]) if b in (STX, ETX, ENQ) else bytes([b])
   r.append(ETX)
   return bytes(r)


def _dec(f):
   """Maskierung aufheben (Gegenstück zu _enc, Rahmenbytes schon entfernt).
   EN: removes the escaping (the counterpart of _enc, frame bytes already removed)."""
   r = bytearray(); esc = False
   for b in f:
      if esc:
         r.append((b - 0x10) & 0xFF); esc = False
      elif b == ENQ:
         esc = True
      else:
         r.append(b)
   return bytes(r)


class _Akku(object):
   """Sehr einfaches Akkumodell (NiMH-artig): Spannung folgt dem Ladezustand.
   Very simple battery model (NiMH-like): voltage follows the state of charge."""

   def __init__(self, zellen=4, kap_ah=2.0, soc=0.3, vorhanden=True):
      self.zellen = zellen; self.kap = kap_ah; self.soc = soc; self.vorhanden = vorhanden

   def spannung(self, strom=0.0):
      """Klemmenspannung: 1,15–1,40 V je Zelle nach Ladezustand plus Innenwiderstand mal Strom.
      EN: terminal voltage: 1.15–1.40 V per cell by state of charge plus internal resistance times current."""
      if not self.vorhanden:
         return 0.0
      u = 1.15 + 0.25 * self.soc + (0.05 if self.soc > 0.98 else 0.0)
      return self.zellen * u + strom * 0.05 * self.zellen

   def fliessen(self, strom, sek):
      self.soc = max(0.0, min(1.02, self.soc + strom * sek / 3600.0 / self.kap))


# ---------------------------------------------------------------------------- ALC 8xxx
class Alc8xxxEmulator(object):
   """Antwortet nach dem Protokoll der ALC-8xxx-Familie (siehe treiber_alc8xxx.py).
   Programme laufen im Zeitraffer ab. / Replies per the ALC 8xxx protocol; programs run time-lapsed."""

   def __init__(self, kennung="h2.08     ", seriennr="WEQ0000001", kanaele=4, zeitraffer=60.0, neu=True,
                beschreibung=None):
      # Mac-App 3.1: Parametergruppen und Vorgabewerte aus der Treiberdatei
      # parameter groups and defaults from the driver file
      from . import treiber_alc8xxx as A8
      self.b = beschreibung or A8._standard()
      self.kennung = kennung; self.seriennr = seriennr; self.neu = neu
      self.zeitraffer = zeitraffer
      self.kan = {}
      # Mac-App 0.8.8 (G36): beim ALC 8000 Index 1–3 („nummer“), sonst 0-basiert / ALC 8000 index 1–3, else 0-based
      erster = 1 if getattr(self.b, "kanal_im_rahmen", "") == "nummer" else 0
      for k in range(erster, erster + kanaele):
         self.kan[k] = dict(akkunr=0x28 + k, typ=1, zellen=4, ientl=5000, ilad=10000, kap=20000000, prog=1,
                            iform=2000, pause=60, flags=0, vollfaktor=250, stufe=0, cap=0, t=None, phase=None,
                            folge=[], messende=0, akku=_Akku(vorhanden=(k != erster + kanaele - 1)))
      self.db = {i: None for i in range(40)}
      self.g = bytes([0x03, 0xE8, 0x03, 0xE8, 0x0B, 0xB8, 0x0C, 0x1C, 0x07, 0x08, 3, 3, 3, 3, 1, 1, 1, 1, 1, 0x28, 0x14])
      self.h = bytes([5, 0xDC] * 4 + [0x10, 0x04, 0x0F, 0xA0, 0x10, 0x68, 0x10, 0x04, 0x09, 0x60, 0x08, 0x98, 0x2E, 0xE0])
      self.j = bytes([0x0A, 0x8C, 1, 0x0E, 0x10, 0x0D, 0x48, 0, 0x1A, 8])
      # weitere Gruppen (z. B. e, z) mit den Vorgabewerten der Treiberdatei / further groups with defaults
      self.param_lesen, self.param_schreiben = {}, {}
      for art, g in self.b.parameter.items():
         self.param_lesen[g["lesen"]] = art
         if g.get("schreiben"):
            self.param_schreiben[g["schreiben"]] = art
         if not hasattr(self, art):
            setattr(self, art, self.b.parameter_saetze[art].schreiben({}))
      self.log = []                 # empfangene Befehle / received commands
      self.korrigiere_strom = None  # (A) – höchster Ladestrom, den der Emulator zuläßt / max charge current allowed
      self.lock = threading.Lock()

   # --- Ablauf eines Programms / program sequence
   def _folge(self, prog):
      return {1: ["L"], 2: ["E"], 3: ["E", "P", "L"], 4: ["L", "P", "E", "P", "L"], 5: ["L"], 6: ["L", "P", "E", "P", "L"],
              7: ["E", "P", "L", "P", "E", "P", "L"], 8: ["L"]}.get(prog, ["L"])

   def _schritt(self, k):
      """Kanal k um die verstrichene Zeit (mal Zeitraffer) weiterrechnen und Loggersätze erzeugen.
      EN: advances channel k by the elapsed time (times the time-lapse factor) and creates logger records."""
      z = self.kan[k]
      if z["stufe"] == 0 or z["t"] is None or z["stufe"] >= 0x6F:
         return
      jetzt = time.monotonic()
      sek = (jetzt - z["t"]) * self.zeitraffer
      z["t"] = jetzt
      a = z["akku"]
      ph = z["phase"]
      if ph == "L":
         i = z["ilad"] / 10000.0
         a.fliessen(i, sek); z["cap"] += i * sek / 3600.0
         if a.soc >= 1.0:
            self._weiter(k)
      elif ph == "E":
         i = z["ientl"] / 10000.0
         a.fliessen(-i, sek); z["cap"] += i * sek / 3600.0
         if a.soc <= 0.0:
            self._weiter(k)
      elif ph == "P":
         z["pausezeit"] = z.get("pausezeit", 0) + sek
         if z["pausezeit"] >= max(30, z["pause"]):
            self._weiter(k)
      # Datenlogger: je 5 s simulierter Zeit ein Satz in den Ring / logger: one record per 5 s simulated
      z["logrest"] = z.get("logrest", 0.0) + sek
      while z["logrest"] >= 5 and len(z.get("ringneu", [])) < 2000:
         z["logrest"] -= 5
         self._satz(k, self._m_roh(k))

   def _weiter(self, k):
      """Nächste Phase des Programms (Laden/Entladen/Pause) oder Ende mit Erhaltung bzw. „Entladen beendet“.
      EN: next phase of the program (charge/discharge/pause) or the end with trickle or "discharge finished"."""
      z = self.kan[k]
      if z["folge"]:
         z["phase"] = z["folge"].pop(0); z["cap"] = 0.0; z["pausezeit"] = 0
         z["stufe"] = {"L": 0x40, "E": 0x30, "P": 0x20}[z["phase"]]
      else:
         z["phase"] = None
         z["stufe"] = 0x80 if z["prog"] != 2 else 0xB0      # Erhaltung bzw. Entladen beendet

   def _satz(self, k, w):
      """Messsatz in den Ringspeicher des Datenloggers legen (Satznummer läuft bei 65000 über).
      EN: puts a record into the ring buffer of the data logger (the record number wraps at 65000)."""
      z = self.kan[k]
      z.setdefault("ring", {})[z["messende"]] = bytes(w)
      z.setdefault("ringneu", []).append(z["messende"])
      z["messende"] = (z["messende"] + 1) % 65000

   # --- Messwerte / measurements
   def _m(self, k):
      self._schritt(k)
      return self._m_roh(k)

   def _m_roh(self, k):
      """Messwert-Bytes: Spannung mV (2), Strom 0,1 mA (2, 0xFFFF = kein Strom), Kapazität 0,1 µAh (4), big-endian.
      EN: measurement bytes: voltage mV (2), current 0.1 mA (2, 0xFFFF = no current), capacity (4), big-endian."""
      z = self.kan[k]; a = z["akku"]
      if z["phase"] == "L":
         i = z["ilad"] / 10000.0; u = a.spannung(i)
      elif z["phase"] == "E":
         i = z["ientl"] / 10000.0; u = a.spannung(-i)
      else:
         i = None; u = a.spannung()
      uu = int(u * 1000) & 0xFFFF
      ii = 0xFFFF if i is None else int(i * 10000)
      cc = int(z["cap"] * 1.0e7)
      return bytes([uu >> 8, uu & 255, ii >> 8, ii & 255]) + cc.to_bytes(4, "big")

   def _p(self, k):
      """Kanalparameter als Bytes (Antwort auf den Parameterbefehl); neue Firmware hängt den Vollfaktor an.
      EN: channel parameters as bytes (reply to the parameter command); new firmware appends the full factor."""
      z = self.kan[k]
      b = bytes([k, z["akkunr"], z["typ"], z["zellen"]]) + z["ientl"].to_bytes(2, "big") + z["ilad"].to_bytes(2, "big") + \
          z["kap"].to_bytes(4, "big") + bytes([z["prog"]]) + z["iform"].to_bytes(2, "big") + z["pause"].to_bytes(2, "big") + \
          bytes([z["flags"]]) + z["messende"].to_bytes(2, "big")
      if self.neu:
         b += bytes([z["vollfaktor"]])
      return b

   def transponder_einlegen(self, platz):
      """Mac-App 3.8 (Test): Akku mit Transponder einlegen. Ist für platz einer angelernt (K platz 1), wird der Platz
      aktiver Akku – wie am ALC 3000 PC. / insert a transponder battery; a learned slot becomes the active battery."""
      if getattr(self, "transponder", {}).get(int(platz)) == 1:
         self.aktiv = int(platz)
         return True
      return False

   def antwort(self, d):
      """Ein dekodierter Befehl -> Antwortbytes (mit Rahmen) oder b'' (threadsicher).
      EN: a decoded command -> the reply bytes (with frame) or b'' (thread safe)."""
      with self.lock:
         return self._antwort(d)

   def _antwort(self, d):
      """Befehl auswerten; der erste Buchstabe wählt den Befehl. / evaluates a command; the first letter selects it."""
      self.log.append(bytes(d))
      c = chr(d[0])
      if c == "u":
         if not self.neu:
            # FW < 2: 9 Byte Firmware + 10 Byte Seriennummer ([B]) / FW < 2: 9 + 10 bytes
            return _enc(b"u" + self.kennung.encode()[:9].ljust(9) + self.seriennr.encode()[:10])
         # FW ≥ 2: 9 Byte Firmware + 2 Byte Upgrade-Status + 10 Byte Seriennummer (CP 3.0.1)
         # EN: FW ≥ 2: 9 bytes firmware + 2 bytes upgrade status + 10 bytes serial number
         return _enc(b"u" + self.kennung.encode()[:9].ljust(9) + b"\x00\x00" + self.seriennr.encode()[:10].ljust(10))
      if c == "t":
         # Mac-App 0.8.8: Akkufühler einstellbar (Vorgabe ABE0h = kein Fühler) / battery sensor settable
         return _enc(b"t" + bytes([getattr(self, "t_akku", 0xABE0) >> 8, getattr(self, "t_akku", 0xABE0) & 0xFF,
                                   0x0B, 0xB8, 0x0D, 0xAC]))
      if c in "pamPAvLlib" and (len(d) < 2 or d[1] not in self.kan):
         return b"\x04"
      if c == "p":
         return _enc(b"p" + self._p(d[1]))
      if c == "P":
         k = d[1]; z = self.kan[k]
         if z["stufe"] != 0:
            return _enc(b"\x04")
         z.update(akkunr=d[2], typ=d[3], zellen=d[4], ientl=d[5] * 256 + d[6], ilad=d[7] * 256 + d[8],
                  kap=int.from_bytes(d[9:13], "big"), prog=d[13], iform=d[14] * 256 + d[15], pause=d[16] * 256 + d[17], flags=d[18])
         if self.neu and len(d) > 19:
            z["vollfaktor"] = d[19]
         if z["zellen"] > 20:
            z["zellen"] = 0
         if self.korrigiere_strom is not None and z["ilad"] > self.korrigiere_strom * 10000:
            z["ilad"] = int(self.korrigiere_strom * 10000)
         return _enc(b"p" + self._p(k))
      if c == "a":
         self._schritt(d[1])
         return _enc(bytes([ord("a"), d[1], self.kan[d[1]]["stufe"]]))
      if c == "A":
         k = d[1]; z = self.kan[k]
         if d[2] & 1:
            z.update(stufe=0, phase=None, t=None)
         elif z["stufe"] == 0 and z["akku"].vorhanden:
            z["folge"] = self._folge(z["prog"]); z["t"] = time.monotonic()
            z["start_idx"] = z["messende"]; z["ringneu"] = []
            z.setdefault("starts", []).append(z["messende"])
            if self.neu:
               # drei Kopfsätze ([A] 18.6) / three header records
               # Datum/Uhrzeit in BCD (CP: 10·(x>>4) + (x & 0Fh)) / date and time in BCD
               bcd = lambda v: ((v // 10) << 4) | (v % 10)
               jetzt = time.localtime()
               self._satz(k, bytes([z["akkunr"], z["prog"], bcd(jetzt.tm_sec), bcd(jetzt.tm_min), bcd(jetzt.tm_hour),
                                    bcd(jetzt.tm_mday), bcd(jetzt.tm_mon), bcd(jetzt.tm_year % 100)]))
               self._satz(k, bytes([z["typ"], z["zellen"]]) + z["kap"].to_bytes(4, "big") + z["ilad"].to_bytes(2, "big"))
               # Mac-App 3.6: 3. Kopfsatz beginnt mit Akkutyp und Zellenzahl ([A] 18.6, ELVjournal 3/2009)
               self._satz(k, bytes([z["typ"], z["zellen"]]) + z["ientl"].to_bytes(2, "big") + z["iform"].to_bytes(2, "big") + z["pause"].to_bytes(2, "big"))
            self._weiter(k)
         return _enc(bytes([ord("a"), k, z["stufe"]]))
      if c == "m":
         return _enc(bytes([ord("m"), d[1]]) + self._m(d[1]))
      if c == "d":
         e = self.db.get(d[1])
         if e is None:
            e = bytes([d[1]]) + b" " * 9 + bytes([0xFF, 0]) + bytes(4 + 2 + 2 + 2 + 1) + (bytes([250, 0xFF]) if self.neu else b"")
         return _enc(b"d" + e)
      if c == "D":
         self.db[d[1]] = bytes(d[1:])
         return _enc(b"d" + self.db[d[1]])
      if c in self.param_lesen:
         art = self.param_lesen[c]
         if self.b.parameter[art].get("nur_fw2") and not self.neu:
            return b"\x04"
         return _enc(c.encode() + getattr(self, art))
      if c in self.param_schreiben:
         art = self.param_schreiben[c]
         setattr(self, art, bytes(d[1:]))
         return _enc(self.b.parameter[art]["lesen"].encode() + bytes(d[1:]))
      if c == "L":
         if not self.neu:
            return b"\x04"
         z = self.kan[d[1]]; z["ring"] = {}; z["ringneu"] = []; z["start_idx"] = z["messende"]
         return _enc(bytes([ord("l"), d[1]]))
      if c == "i":
         if not self.neu:
            return b"\x04"
         z = self.kan[d[1]]
         ring = z.get("starts", [])[-11:]
         if not ring:
            return _enc(bytes([ord("i"), d[1]]) + b"\xff\xff" + b"\xff\xff" * 11)
         eint = [0xFFFF] * 11
         for n, st in enumerate(ring):
            eint[n] = st
         return _enc(bytes([ord("i"), d[1]]) + ring[-1].to_bytes(2, "big") + b"".join(x.to_bytes(2, "big") for x in eint))
      if c == "b":
         z = self.kan[d[1]]; st = d[2] * 256 + d[3]
         r = z.get("ring", {})
         kopf = r.get(st, b"\xff" * 8) + r.get((st + 1) % 65000, b"\xff" * 8) + r.get((st + 2) % 65000, b"\xff" * 8)
         # 24 Byte Kopfsätze: Akkunr, Prog, s, min, h, Tag, Mon, Jahr | Typ, Zellen, Kap4, ILad2 | ?2, IEntl2, IForm2, Pause2
         k1, k2, k3 = kopf[0:8], kopf[8:16], kopf[16:24]
         return _enc(bytes([ord("b"), d[1], d[2], d[3]]) + k1 + k2 + k3)
      # Mac-App 3.6: Echtzeituhr (nur ALC 5000 Mobile) und aktiver Akku/Transponder (nur ALC 3000 PC)
      # real-time clock (5000 only) and active battery/transponder (3000 only), ELVjournal 3/2009
      if c in "cC" and self.b.kann("echtzeituhr"):
         if c == "C" and len(d) >= 7:
            self.uhr = bytes(d[1:7])
         if getattr(self, "uhr", None) is None:
            bcd = lambda v: ((v // 10) << 4) | (v % 10)
            j = time.localtime()
            self.uhr = bytes(bcd(x) for x in (j.tm_sec, j.tm_min, j.tm_hour, j.tm_mday, j.tm_mon, j.tm_year % 100))
         return _enc(b"c" + self.uhr)
      if c in "nN" and self.b.kann("transponder"):
         if c == "N" and len(d) >= 2:
            self.aktiv = d[1]
         return _enc(bytes([ord("n"), getattr(self, "aktiv", 0)]))
      if c == "K" and self.b.kann("transponder") and len(d) >= 3:
         self.transponder = getattr(self, "transponder", {}); self.transponder[d[1]] = d[2]
         return _enc(bytes([ord("k"), d[1], d[2]]))
      if c == "v":
         blk = d[2] * 256 + d[3]
         if blk > 650:
            return b"\x04"
         ring = self.kan[d[1]].get("ring", {})
         saetze = bytearray()
         for j in range(100):
            saetze += ring.get(blk * 100 + j, b"\xff" * 8)
         return _enc(bytes([ord("v"), d[1], d[2], d[3]]) + bytes(saetze))
      return _enc(b"\x04")


# ---------------------------------------------------------------------------- ALC 7000
class Alc7000Emulator(object):
   """Antwortet nach dem ALC-7000-Protokoll (siehe alcrs232.py). / Replies per the ALC 7000 protocol."""

   def __init__(self, zeitraffer=60.0):
      """Vier Kanäle mit Vorgaben; in Kanal 3 steckt kein Akku (zum Testen der Leer-Anzeige).
      EN: four channels with defaults; channel 3 has no battery (to test the empty display)."""
      self.zeitraffer = zeitraffer
      self.kan = {k: dict(f=0, u=4, i=1000, e=500, k=200, t=0, a=0, s=1, h=0, start=None, akku=_Akku(vorhanden=(k != 3)),
                          tl=None, folge=[], cap=0.0, stoer=None, klein=None) for k in range(4)}
      self.log = []
      self.lock = threading.Lock()

   # Mac-App 0.9.2: Szenarien aus dem Gerätebefund 27.12.2026 (Kanal 1, Akku 58) – für Tests der Kanallogik.
   # 0.9.2: scenarios from the device finding 2026-12-27 (channel 1, battery 58) – for tests of the channel logic.
   def abbruch_kein_akku(self, kanal, u_mv=92, beim_start=False):
      """Gerät „bricht ab“ wie am 27.12.: Kanal bleibt aktiv (a=1), meldet aber „kein Akku“ (s=0), 0 mA und eine
      Restspannung (92 mV). beim_start=True: erst beim nächsten Start über die Schnittstelle (wie am Gerät: gleich
      nach dem Start). kanal = 1…4.
      device "aborts" as on 2026-12-27: channel stays active (a=1) but reports "no battery" (s=0), 0 mA, residual
      voltage (92 mV). beim_start=True: only at the next start via the interface. kanal = 1…4."""
      with self.lock:
         if beim_start:
            self.kan[kanal - 1]["stoer_beim_start"] = ("kein_akku", int(u_mv))
         else:
            self.kan[kanal - 1].update(stoer=("kein_akku", int(u_mv)), s=0, h=0)

   def am_geraet_beenden(self, kanal, s=2):
      """Programm endet am Gerät (Taste bzw. fertig): a=0, Akkustatus s (2 = voll, 3 = leer). kanal = 1…4.
      the program ends on the device (key or done): a=0, battery status s (2 = full, 3 = empty). kanal = 1…4."""
      with self.lock:
         self.kan[kanal - 1].update(a=0, s=int(s), h=0, stoer=None, klein=None)

   def am_geraet_starten(self, kanal, prog, strom_ma=None):
      """Programm am Gerät selbst starten (Tasten), ohne daß der Kanal dazwischen „inaktiv“ meldet. strom_ma: fester
      kleiner Strom (z. B. 3 mA wie die Auffrisch-Pulse am 27.12.), sonst normale Simulation. kanal = 1…4.
      start a program on the device itself (keys) without the channel reporting "inactive" in between. strom_ma: fixed
      small current (e.g. 3 mA like the refresh pulses on 2026-12-27), else normal simulation. kanal = 1…4."""
      with self.lock:
         z = self.kan[kanal - 1]
         z.update(f=int(prog), a=1, s=1 if z["akku"].vorhanden else 0, tl=None, folge=[], h=0, cap=0.0, stoer=None,
                  klein=strom_ma)

   def _sim(self, z):
      """Kanal weiterrechnen, liefert (Spannung mV, Strom mA); h: 1 = Laden, 2 = Entladen.
      EN: advances the channel, returns (voltage mV, current mA); h: 1 = charge, 2 = discharge."""
      a = z["akku"]
      if not a.vorhanden:
         z["s"] = 0
      if z.get("stoer"):                  # Mac-App 0.9.2: „kein Akku“ bei aktivem Kanal / "no battery" while active
         z["s"] = 0
         return z["stoer"][1], 0
      if not z["a"]:
         return int(a.spannung() * 1000), 0
      if z.get("klein"):                  # Mac-App 0.9.2: Pulsbetrieb mit kaum Strom / pulse mode with hardly any current
         z["h"] = 2 if z["h"] == 1 else 1
         return int(a.spannung() * 1000), int(z["klein"])
      jetzt = time.monotonic(); sek = (jetzt - (z["tl"] or jetzt)) * self.zeitraffer; z["tl"] = jetzt
      if not z["folge"] and z["h"] == 0:
         z["folge"] = {0: ["L"], 1: ["E"], 2: ["E", "L"], 3: ["L", "E", "L"], 4: ["E", "L", "E", "L"], 5: ["L"]}.get(z["f"], ["L"])
         z["h"] = 1 if z["folge"][0] == "L" else 2; z["folge"].pop(0)
      if z["h"] == 1:
         a.fliessen(z["i"] / 1000.0, sek); z["cap"] = 0
         if a.soc >= 1.0:
            self._weiter(z)
         return int(a.spannung(z["i"] / 1000.0) * 1000), z["i"]
      a.fliessen(-z["e"] / 1000.0, sek); z["cap"] += z["e"] / 1000.0 * sek / 3600.0
      if a.soc <= 0.0:
         self._weiter(z)
      return int(a.spannung(-z["e"] / 1000.0) * 1000), z["e"]

   def _weiter(self, z):
      """Nächste Phase oder Ende (Status 2 = geladen, 3 = entladen). / next phase or the end (status 2/3)."""
      if z["folge"]:
         z["h"] = 1 if z["folge"].pop(0) == "L" else 2
      else:
         z.update(a=0, s=(2 if z["h"] == 1 else 3), h=0)

   def antwort(self, d):
      """Befehl beantworten: Großbuchstabe = Wert setzen (ACK), Kleinbuchstabe = Wert lesen (STX…ETX).
      EN: answers a command: upper case = set a value (ACK), lower case = read a value (STX…ETX)."""
      with self.lock:
         self.log.append(bytes(d))
         c = chr(d[0])
         if c == "v":
            return b"\x02ALC7000\x03"
         if c == "V":
            return b"\x021.3\x03"
         z = self.kan[d[1]]; p = d[2:4]
         if c.isupper():
            key = c.lower()
            z[key] = p[0] if key in "afut" else p[0] * 256 + p[1]
            if key == "a":
               z.update(tl=None, folge=[], h=0, cap=0.0, s=1 if z["akku"].vorhanden else 0, stoer=None, klein=None)
               if z["a"] and z.get("stoer_beim_start"):        # Mac-App 0.9.2: Abbruch gleich nach dem Start
                  z.update(stoer=z.pop("stoer_beim_start"), s=0)
            return b"\x06"
         if c == "w":
            u, i = self._sim(z)
            bs = []
            for x in (u, i, int(z["cap"] * 100)):
               bs += [x // 256 & 255, x % 256]
         elif c in "iek":
            bs = [z[c] // 256, z[c] % 256]
         else:
            if c in "sh":
               self._sim(z)
            bs = [z[c]]
         r = bytearray([STX])
         for b in bs:
            r += bytes([ENQ, b + 0x10]) if b in (2, 3, 5) else bytes([b])
         r.append(ETX)
         return bytes(r)


# ---------------------------------------------------------------------------- Anschluß / connection
class FakeSeriell(object):
   """pyserial-Ersatz im Prozeß: write gibt Befehle an den Emulator, read liefert dessen Antworten.
   EN: in-process pyserial replacement: write passes commands to the emulator, read returns its replies."""

   def __init__(self, emu, verzoegerung=0.0):
      self.emu = emu; self.ein = bytearray(); self.aus = bytearray(); self.verz = verzoegerung
      self.is_open = True

   def write(self, b):
      # DE: vollständige Rahmen sofort beantworten, Reste für den nächsten Aufruf aufheben.
      # EN: answer complete frames at once, keep the rest for the next call.
      self.ein += bytes(b)
      if hasattr(self.emu, "zerlegen"):
         # Mac-App 3.7: Emulator mit eigenem Rahmen (ALM: SOH … EOT) / emulator with its own framing
         aus, self.ein = self.emu.zerlegen(self.ein)
         if aus and self.verz:
            time.sleep(self.verz)
         self.aus += aus
         return len(b)
      # Mac-App 0.9.2: ETX nur NACH dem STX suchen (ein ETX vor dem ersten STX gab ValueError); Unrat vor dem
      # STX verwerfen und auf das ETX warten. / look for ETX only AFTER the STX (an ETX before the first STX gave
      # ValueError); drop junk before the STX and wait for the ETX.
      while STX in self.ein:
         a = self.ein.index(STX); e = self.ein.find(ETX, a)
         if e < 0:
            del self.ein[:a]
            break
         d = _dec(self.ein[a + 1:e]); del self.ein[:e + 1]
         if d:
            if self.verz:
               time.sleep(self.verz)
            self.aus += self.emu.antwort(d)
      return len(b)

   def read(self, n=1):
      """Bis n Antwortbytes; leer nach 1 ms wie ein Timeout. / up to n reply bytes; empty after 1 ms like a timeout."""
      if not self.aus:
         time.sleep(0.001)
         return b""
      r = bytes(self.aus[:n]); del self.aus[:n]
      return r

   def reset_input_buffer(self):
      self.aus.clear()

   flushInput = reset_input_buffer

   def close(self):
      self.is_open = False


# ---------------------------------------------------------------------------- Mac-App 3.7: ALM
class AlmEmulator(object):
   """Antwortet nach dem ALM-Protokoll (SOH + Befehl + ASCII + EOT → Text + ETX bzw. ACK ETX), siehe treiber_alm.py.
   variante: Antwort auf „v“ (1 = ALM 7010, 2 = 7006, 3 = 7004, 9 = 9010). Programme laufen im Zeitraffer.
   Replies per the ALM protocol; variante is the reply to "v"; programs run time-lapsed."""

   def __init__(self, variante="3", kanaele=1, zeitraffer=60.0, beschreibung=None):
      """Kanäle 1…kanaele mit Vorgaben anlegen; Kanal 1 ist zuerst gewählt.
      EN: creates channels 1…kanaele with defaults; channel 1 is selected first."""
      self.variante = variante; self.zeitraffer = zeitraffer; self.b = beschreibung
      self.praefix_ab_mv = 0           # Mac-App 0.4.1: >0 = Präfix-Sätze ab dieser Spannung (Test) / prefixed records (test)
      self.kan = {k: dict(f="L", s=0, typ="N", kap=200, n=4, strom=("C", 10), il=None, ie=None, anzeige="U",
                          akku=_Akku(vorhanden=True), folge=[], phase=None, t=None, cap=0.0)
                  for k in range(1, max(1, kanaele) + 1)}
      self.k = 1
      self.log = []
      self.lock = threading.Lock()
      self.antwort_02 = False          # Test: führendes STX vor der Antwort (Treiber muß es überlesen)

   def zerlegen(self, buf):
      """Vollständige Befehle (SOH … EOT) aus buf beantworten. Liefert (Antwortbytes, Rest).
      EN: answers the complete commands (SOH … EOT) in buf. Returns (reply bytes, rest)."""
      aus = bytearray(); buf = bytearray(buf)
      while 0x01 in buf and 0x04 in buf[buf.index(0x01):]:
         a = buf.index(0x01); e = buf.index(0x04, a)
         text = bytes(buf[a + 1:e]).decode("ascii", "replace"); del buf[:e + 1]
         with self.lock:
            r = self._antwort(text)
         if r is not None:
            aus += (b"\x02" if self.antwort_02 else b"") + r
      return bytes(aus), buf

   def _i(self, z):
      """Strom in A aus der Stromvorgabe. / current in A from the current setting."""
      art = z["strom"]
      if art[0] == "C":
         return z["kap"] / 100.0 / art[1]
      if art[0] == "S":
         return 4.0 * z["kap"] / 100.0
      return art[1] / 1000.0

   def _schritt(self, k):
      """Kanal k um die verstrichene Zeit weiterrechnen; Entladen endet bei 2 % Ladezustand.
      EN: advances channel k by the elapsed time; a discharge ends at 2 % state of charge."""
      z = self.kan[k]
      if not z["s"] or z["t"] is None:
         return
      jetzt = time.monotonic(); sek = (jetzt - z["t"]) * self.zeitraffer; z["t"] = jetzt
      i = (z["il"] if z["il"] else self._i(z)) if z["phase"] == "L" else ((z["ie"] if z["ie"] else self._i(z)) if z["phase"] == "E" else 0.0)
      a = z["akku"]
      if z["phase"] == "L":
         a.fliessen(i, sek); z["cap"] += i * sek / 3600.0
         if a.soc >= 1.0:
            self._weiter(z)
      elif z["phase"] == "E":
         a.fliessen(-i, sek); z["cap"] += i * sek / 3600.0
         if a.soc <= 0.02:
            self._weiter(z)

   def _weiter(self, z):
      """Nächste Phase oder Ende (Laden → Erhaltung, Entladen → aus). / next phase or the end (charge → trickle)."""
      z["cap"] = 0.0
      if z["folge"]:
         z["phase"] = z["folge"].pop(0)
      else:
         # Laden endet in der Erhaltung (aktiv, Zustand „ “), Entladen stoppt / charge → trickle, discharge stops
         if z["phase"] == "L":
            z["phase"] = " "
         else:
            z["phase"] = None; z["s"] = 0

   def _antwort(self, text):
      """Einen ALM-Befehl (Text ohne SOH/EOT) beantworten; None = keine Antwort.
      EN: answers one ALM command (text without SOH/EOT); None = no reply."""
      self.log.append(text)
      if not text:
         return None
      c, p = text[0], text[1:]
      z = self.kan[self.k]
      ok = b"\x06\x03"
      if c == "f":
         return z["f"].encode() + b"\x03"
      if c == "v":
         return self.variante.encode() + b"\x03"
      if c == "k":
         return str(self.k).encode() + b"\x03"
      if c == "K":
         if p.strip() in [str(x) for x in self.kan]:
            self.k = int(p.strip())
            return ok
         return None
      if c == "s":
         self._schritt(self.k)
         return str(z["s"]).encode() + b"\x03"
      if c == "w":
         self._schritt(self.k)
         a = z["akku"]
         ph = z["phase"] if z["s"] else None
         i = 0.0
         if ph == "L":
            i = z["il"] if z["il"] else self._i(z)
         elif ph == "E":
            i = z["ie"] if z["ie"] else self._i(z)
         u = int(round(a.spannung(i if ph == "L" else -i) * 1000))
         st = ph if ph in ("L", "E") else " "
         # Mac-App 0.4.1: feste Breite wie bei LogView (je 5 Ziffern); Präfix-Sätze nur auf Wunsch (praefix_ab_mv)
         # fixed width as in LogView; prefixed records only on request (to test that they are rejected)
         if self.praefix_ab_mv and u >= self.praefix_ab_mv:
            return ("%s:%s,%05d,%05d" % (st, ":" + str(u // 10)[1:], int(round(i * 1000)), int(round(z["cap"] * 100)))).encode() + b"\x03"
         return ("%s%05d,%05d,%05d" % (st, min(u, 99999), int(round(i * 1000)), int(round(z["cap"] * 100)))).encode() + b"\x03"
      if c == "i":
         art = z["strom"]
         t = "S" if art[0] == "S" else ("C%d" % art[1] if art[0] == "C" else "M%d" % art[1])
         return t.encode() + b"\x03"
      if c == "a":
         return z["anzeige"].encode() + b"\x03"
      if z["s"] and c in "FTPI":
         return None                    # während des Laufs keine Programmierung / no programming while running
      if c == "F" and p[:1] in "LEATWFZ":
         z["f"] = p[:1]; return ok
      if c == "T" and p[:1] in "NLB":
         z["typ"] = p[:1]; return ok
      if c == "P":
         try:
            kap, n = (int(x) for x in p.split(","))
         except ValueError:
            return None
         z["kap"], z["n"] = kap, n; z["akku"].kap = max(0.01, kap / 100.0); z["akku"].zellen = max(1, n)
         return ok
      if c == "I":
         if p == "S":
            z["strom"] = ("S",)
         elif p[:1] == "C" and p[1:] in ("20", "10", "5", "1"):
            z["strom"] = ("C", int(p[1:]))
         elif p[:1] == "M" and p[1:].isdigit():
            z["strom"] = ("M", int(p[1:]))
         elif p[:1] in "LE" and p[1:].isdigit() and self.variante == "9":
            z["il" if p[0] == "L" else "ie"] = int(p[1:]) / 1000.0
         else:
            return None
         return ok
      if c == "S" and p[:1] in "01":
         if p[0] == "1":
            z["s"] = 1; z["t"] = time.monotonic(); z["cap"] = 0.0
            z["folge"] = {"L": ["L"], "E": ["E"], "A": ["E", "L"], "T": ["L", "E", "L"], "W": ["L"],
                          "F": ["E", "L"], "Z": ["E", "L", "E", "L"]}[z["f"]]
            z["phase"] = z["folge"].pop(0)
         else:
            z["s"] = 0; z["phase"] = None; z["t"] = None
         return ok
      if c in "AM":
         if c == "A":
            z["anzeige"] = p[:1] or "U"
         return ok
      return None


def pty_starten(emu, ttydatei=None, verzoegerung=0.0):
   """Emulator an einem Pseudo-Terminal betreiben (Hintergrund-Thread). Liefert den Gerätenamen.
   Run the emulator on a pseudo terminal (background thread). Returns the device name."""
   import os, pty, tty
   m, s = pty.openpty(); tty.setraw(s)
   name = os.ttyname(s)
   if ttydatei:
      with open(ttydatei, "w") as f:
         f.write(name)

   def lauf():
      # DE: Leseschleife am Master-Ende des Pseudo-Terminals; endet, wenn das Terminal geschlossen wird.
      # EN: read loop on the master side of the pseudo terminal; ends when the terminal is closed.
      buf = bytearray()
      while True:
         try:
            buf += os.read(m, 256)
         except OSError:
            return
         if hasattr(emu, "zerlegen"):
            aus, buf = emu.zerlegen(buf)
            if aus:
               if verzoegerung:
                  time.sleep(verzoegerung)
               os.write(m, aus)
            continue
         # Mac-App 0.9.2: wie FakeSeriell.write – ETX erst nach dem STX suchen / as FakeSeriell.write
         while STX in buf:
            a = buf.index(STX); e = buf.find(ETX, a)
            if e < 0:
               del buf[:a]
               break
            d = _dec(buf[a + 1:e]); del buf[:e + 1]
            if d:
               if verzoegerung:
                  time.sleep(verzoegerung)
               os.write(m, emu.antwort(d))
   threading.Thread(target=lauf, daemon=True).start()
   return name, (m, s)


def aus_beschreibung(b, zeitraffer=60.0):
   """Nachbau für eine Treiberdatei der Familie elv-stx (ab 3.7 auch elv-alm). / emulator for a driver file."""
   if b.protokoll == "elv-alm":
      return AlmEmulator(variante=str(b.emulator.get("variante") or b.erkennung.get("variante") or "3"),
                         kanaele=b.kanaele, zeitraffer=zeitraffer, beschreibung=b)
   if b.protokoll == "alc7000":
      return Alc7000Emulator(zeitraffer=zeitraffer)
   e = b.emulator
   kenn = e.get("kennung") or (b.erkennung.get("kennbuchstaben", ["h"])[0] + "2.00")
   var = b.variante(kenn[0]) or {}
   neu = bool(var.get("fw2", True))
   return Alc8xxxEmulator(kennung=kenn.ljust(10 if neu else 9), seriennr=e.get("seriennummer", "EMU0000001"),
                          kanaele=b.kanaele, zeitraffer=zeitraffer, neu=neu, beschreibung=b)


def main():
   """Kommandozeile: Emulator für ein Modell an einem Pseudo-Terminal starten und laufen lassen.
   EN: command line: starts the emulator for a model on a pseudo terminal and keeps it running."""
   import sys
   art = sys.argv[1] if len(sys.argv) > 1 else "alc8500-2"
   datei = sys.argv[2] if len(sys.argv) > 2 else None
   raffer = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
   from . import treiberdatei
   b = treiberdatei.beschreibung(art)
   if b is None:
      raise SystemExit("Unbekanntes Modell „%s“. Bekannt: %s" % (art, ", ".join(x.schluessel for x in treiberdatei.alle()[0])))
   emu = aus_beschreibung(b, raffer)
   name, _ = pty_starten(emu, datei, verzoegerung=0.02)
   print("Emulator %s an %s (Zeitraffer %g)" % (art, name, raffer), flush=True)
   while True:
      time.sleep(3600)


if __name__ == "__main__":
   main()
