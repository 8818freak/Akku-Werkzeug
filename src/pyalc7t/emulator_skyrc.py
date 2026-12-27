# -*- coding: utf-8 -*-
# Mac-App 0.5.0: Nachbau des SkyRC MC3000 für Tests (USB-HID und Bluetooth LE) – kein echtes Gerät nötig
# Mac app 0.5.0: SkyRC MC3000 emulator for tests (USB HID and Bluetooth LE) – no real device needed
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Bildet die Rahmen aus Doku/Protokoll_SkyRC_MC3000.md nach. Verbotene Befehle (USB 0x88, BLE 0x66) werden NICHT
# ausgeführt, sondern in self.verboten vermerkt – Tests prüfen, daß die Liste leer bleibt.
# forbidden commands are recorded in self.verboten, never executed – tests check the list stays empty.
#
import time

START = 0x0F
T_AKKU_C = 25.3                  # Schachttemperatur des Nachbaus in °C / emulated slot temperature in °C
T_SYSTEM_C = 31.2                # Systemtemperatur in °C / system temperature in °C


def _b16(x):
   x = max(0, min(0xFFFF, int(round(x))))
   return [x >> 8, x & 0xFF]


class Schacht(object):
   """Zustand eines nachgebildeten Schachts mit Akku, Meßwerten und Programm. / state of one emulated slot."""
   def __init__(self, nr):
      """Schacht leer, Zustand 0, mit einem Vorgabeprogramm. / slot empty, state 0, with a default program."""
      self.nr = nr
      self.akku = False
      self.u = 0.0                     # mV
      self.i = 0                       # mA
      self.c = 0.0                     # mAh
      self.zustand = 0
      self.zeit = 0.0
      self.prog = dict(typ=3, modus=0, kap=0, ilad=500, ientl=500, u_entl=1000, u_lade=1650, i_end=500,
                       i_reduce=500, zyklen=1, ruhe_laden=10, ruhe_entl=10, zyklusart=1, delta_peak=3, trickle=0,
                       trickle_zeit=0, u_restart=0, t_ab=45, zeit_ab=0)
      self.geschrieben = True          # jeder Schacht hat ein Programm / every slot has a program


class Mc3000Emulator(object):
   """Vier Schächte; einfache Lade-/Entladekurve im Zeitraffer. / four slots; simple curve in time lapse."""

   def __init__(self, fw=(1, 15), zeitraffer=60.0, t_einheit=0):
      """Drei Schächte mit Akku (zwei NiMH, ein Li-Ion), einer leer; Eigenheiten des echten Geräts ab Werk aus.
      three slots with a battery (two NiMH, one Li-Ion), one empty; quirks of the real device off by default."""
      self.fw = fw
      self.zeitraffer = zeitraffer
      # Mac-App 0.8.7 (S10): 0 = °C, 1 = °F; Temperaturen und CUT TEMP gelten wie am Gerät in dieser Einheit
      # 0.8.7 (S10): 0 = °C, 1 = °F; temperatures and CUT TEMP are in this unit, as on the device
      self.t_einheit = t_einheit
      self.schaechte = [Schacht(n) for n in range(4)]
      for s, u in zip(self.schaechte, (1250.0, 1200.0, 0.0, 3700.0)):
         s.akku = u > 0; s.u = u
      self.schaechte[3].prog.update(typ=0, u_lade=4200, u_entl=3000)
      # Mac-App 0.8.8: Nachbildung bekannter Eigenheiten (ab Werk aus) / emulate known quirks (off by default)
      #   still_zuruecksetzen: 0x11 per USB wird quittiert, der Schacht aber still auf Li-Ion-Vorgaben gesetzt (M1)
      #   ble_verbunden: SkyRC-App per Bluetooth verbunden → USB schweigt (M2)
      #   usb_leer_mv: Spannung, die ein LEERER Schacht per USB meldet (echtes Gerät ≈ 1000 mV, M3)
      #   falsches_echo: so oft antwortet 0x55 mit einem falschen Schacht (S11)
      self.still_zuruecksetzen = False
      self.ble_verbunden = False
      self.usb_leer_mv = 0
      self.falsches_echo = 0
      self.log = []                    # (art, befehl, daten) / (kind, command, data)
      self.verboten = []
      self._t = time.monotonic()

   # ------------------------------------------------------------------ Simulation
   def _schritt(self):
      """Simulation bis jetzt fortschreiben (im Zeitraffer); Laden/Entladen endet bei Kapazität oder Spannung.
      advances the simulation to now (time lapse); charging/discharging ends at capacity or voltage."""
      jetzt = time.monotonic()
      dt = (jetzt - self._t) * self.zeitraffer
      self._t = jetzt
      for s in self.schaechte:
         p = s.prog
         if s.zustand == 1:
            s.i = p["ilad"]; s.c += s.i * dt / 3600.0; s.zeit += dt
            s.u = min(p["u_lade"], s.u + dt * 0.05)
            if (p["kap"] and s.c >= p["kap"]) or s.u >= p["u_lade"]:
               s.zustand = 4; s.i = 0
         elif s.zustand == 2:
            s.i = p["ientl"]; s.c += s.i * dt / 3600.0; s.zeit += dt
            s.u = max(p["u_entl"], s.u - dt * 0.05)
            if s.u <= p["u_entl"]:
               s.zustand = 4; s.i = 0

   def _grad(self, c):
      """°C → Systemeinheit des Nachbaus (Mac-App 0.8.7). / °C → emulated system unit."""
      return c * 9.0 / 5.0 + 32.0 if self.t_einheit == 1 else c

   def _starten(self, s):
      """Startet einen bereiten Schacht; der Modus „Entladen“ hat je nach Akkutyp eine andere Nummer.
      starts a ready slot; the "discharge" mode has a different number depending on the battery type."""
      if s.akku and s.zustand in (0, 4) and s.geschrieben:
         s.zustand = 2 if s.prog["modus"] == (2 if s.prog["typ"] in (5, 7) else 3) else 1
         s.c = 0.0; s.zeit = 0.0

   # ------------------------------------------------------------------ USB
   def usb(self, rahmen):
      """64-Byte-USB-HID-Rahmen → Antwortrahmen oder None (kaputter Rahmen, Startbefehl, verbotener Befehl).
      64-byte USB HID frame → reply frame or None (bad frame, start command, forbidden command)."""
      r = bytes(rahmen)
      if len(r) != 64 or r[0] != START:
         return None
      ll, befehl = r[1], r[2]
      daten = r[4:ll + 1]
      # DE: Prüfsumme = Summe ab Befehlsbyte, danach muß FF FF folgen; sonst wie das Gerät schweigen.
      # EN: checksum = sum from the command byte, followed by FF FF; otherwise stay silent like the device.
      if (sum(r[2:ll + 1]) & 0xFF) != r[ll + 1] or r[ll + 2:ll + 4] != b"\xff\xff":
         return None
      self.log.append(("usb", befehl, daten))
      if self.ble_verbunden:           # Mac-App 0.8.8 (M2): USB schweigt / USB stays silent
         return None
      if befehl == 0x88:
         self.verboten.append(("usb", befehl)); return None
      self._schritt()
      a = [0] * 64
      a[0] = befehl
      if befehl == 0x55:
         s = self.schaechte[daten[0]]; p = s.prog
         a[1] = s.nr; a[2] = p["typ"]; a[3] = p["modus"]; a[4] = 1; a[5] = s.zustand
         if self.falsches_echo > 0:
            self.falsches_echo -= 1; a[1] = (s.nr + 1) % 4
         u = s.u if s.akku else max(s.u, self.usb_leer_mv)
         # Mac-App 0.9.2 (geprüft, bewußt): USB meldet die Laufzeit um 1 erhöht wie das Gerät, der Treiber zieht
         # sie ab (treiber_skyrc.messung_usb); BLE meldet sie unverändert. / checked, deliberate: USB reports the
         # run time plus 1 like the device, the driver subtracts it; BLE reports it unchanged.
         a[6:8] = _b16(s.zeit + 1); a[8:10] = _b16(u); a[10:12] = _b16(s.i); a[12:14] = _b16(int(s.c))
         a[14:16] = _b16(self._grad(T_AKKU_C) * 10); a[16:18] = _b16(45); a[18:20] = _b16(self._grad(T_SYSTEM_C) * 10)
         a[20:22] = _b16(s.c * s.u / 1000.0); a[22:24] = _b16(s.u * s.i / 1000.0)
         a[24] = int((s.c - int(s.c)) * 10); a[25:27] = _b16(s.u)
      elif befehl == 0x5F:
         s = self.schaechte[daten[0]]; p = s.prog
         a[1] = s.nr; a[2] = 1 if s.zustand in (1, 2, 3) else 0; a[3] = p["typ"]; a[4] = p["modus"]
         a[5:7] = _b16(p["kap"]); a[7:9] = _b16(p["ilad"]); a[9:11] = _b16(p["ientl"])
         a[11:13] = _b16(p["u_entl"]); a[13:15] = _b16(p["u_lade"]); a[15:17] = _b16(p["i_end"])
         a[17:19] = _b16(p["i_reduce"]); a[19] = p["zyklen"]; a[20] = p["ruhe_laden"]; a[21] = p["zyklusart"]
         a[22] = p["delta_peak"]; a[23] = p["trickle"] // 10; a[24:26] = _b16(p["u_restart"]); a[26] = p["t_ab"]
         a[27:29] = _b16(p["zeit_ab"]); a[29] = self.t_einheit; a[30] = p["trickle_zeit"]; a[31] = p["ruhe_entl"]
      elif befehl == 0x5A:
         a[3:7] = [1, 2, 3, 4]; a[8] = self.t_einheit; a[9] = 1
         a[16:22] = list(b"100083"); a[27], a[28] = self.fw; a[29] = 22
         a[31] = (0x100 - sum(a[16:31])) & 0xFF
      elif befehl == 0x11:
         # DE: Ab Firmware 1.12 ist der Programmrahmen länger (Kapazität 16 Bit, Ruhe beim Entladen).
         # EN: from firmware 1.12 on the program frame is longer (16-bit capacity, rest after discharge).
         neu = self.fw >= (1, 12)
         s = self.schaechte[daten[0]]
         if s.zustand in (1, 2, 3):
            return None
         p = s.prog
         p["typ"] = daten[1]
         if neu:
            w = daten
            p.update(kap=(w[2] << 8) | w[3], modus=w[4], ilad=(w[5] << 8) | w[6], ientl=(w[7] << 8) | w[8],
                     u_entl=(w[9] << 8) | w[10], u_lade=(w[11] << 8) | w[12], i_end=(w[13] << 8) | w[14],
                     i_reduce=(w[15] << 8) | w[16], zyklen=w[17], ruhe_laden=w[18], ruhe_entl=w[19],
                     zyklusart=w[20], delta_peak=w[21], trickle=w[22] * 10, trickle_zeit=w[23], t_ab=w[24],
                     zeit_ab=(w[25] << 8) | w[26], u_restart=(w[27] << 8) | w[28])
         else:
            w = daten
            p.update(kap=w[2] * 100, modus=w[3], ilad=(w[4] << 8) | w[5], ientl=(w[6] << 8) | w[7],
                     u_entl=(w[8] << 8) | w[9], u_lade=(w[10] << 8) | w[11], i_end=(w[12] << 8) | w[13],
                     i_reduce=(w[14] << 8) | w[15], zyklen=w[16], ruhe_laden=w[17], zyklusart=w[18],
                     delta_peak=w[19], trickle=w[20] * 10, t_ab=w[21], zeit_ab=(w[22] << 8) | w[23],
                     u_restart=(w[24] << 8) | w[25])
         s.geschrieben = True
         if self.still_zuruecksetzen:
            # Mac-App 0.8.8 (M1): wie das echte Gerät bei Fehlwerten – Li-Ion-Vorgaben, trotzdem quittiert
            # 0.8.8 (M1): like the real device with bad values – Li-Ion defaults, acknowledged anyway
            p.update(typ=0, modus=0, u_lade=4200, u_entl=3000)
         a[0] = 0xF0
      elif befehl == 0x05:
         for s in self.schaechte:      # alle bereiten Schächte / all ready slots
            self._starten(s)
         return None
      elif befehl == 0xFE:
         for s in self.schaechte:
            if s.zustand in (1, 2, 3):
               s.zustand = 0; s.i = 0
         return None
      else:
         return None
      a[63] = sum(a[:63]) & 0xFF
      return bytes(a)

   # ------------------------------------------------------------------ BLE
   def ble(self, rahmen):
      """Ein oder zwei 20-Byte-Rahmen → Antwortrahmen (20 Byte) oder None. / one or two frames → reply."""
      liste = rahmen if isinstance(rahmen, (list, tuple)) else [rahmen]
      r = b"".join(bytes(x) for x in liste)
      if r[0] != START:
         return None
      befehl = r[1]
      if befehl == 0x11:
         if len(r) != 40 or (sum(r[:39]) & 0xFF) != r[39]:
            return None
      elif len(r) != 20 or (sum(r[:19]) & 0xFF) != r[19]:
         return None
      self.log.append(("ble", befehl, r[2:]))
      if befehl == 0x66:
         self.verboten.append(("ble", befehl)); return None
      self._schritt()
      a = [0] * 20
      a[0] = START; a[1] = befehl
      if befehl == 0x55:
         s = self.schaechte[r[2]]; p = s.prog
         a[2] = s.nr; a[3] = p["typ"]; a[4] = p["modus"]; a[5] = 1; a[6] = s.zustand
         a[7:9] = _b16(s.zeit); a[9:11] = _b16(s.u); a[11:13] = _b16(s.i); a[13:15] = _b16(int(s.c))
         a[15] = int(round(self._grad(25.0))); a[16:18] = _b16(45)
         a[18] = sum((1 << (4 + x.nr)) for x in self.schaechte if x.zustand == 4)
      elif befehl == 0x57:
         a[14], a[15] = self.fw; a[16] = 22
      elif befehl == 0x61:
         a[2] = self.t_einheit; a[3] = 1; a[4] = 1; a[6] = 0; a[7:9] = _b16(11000)
      elif befehl in (0x05, 0xFE):
         m = r[2]
         for s in self.schaechte:
            if m & (1 << s.nr):
               if befehl == 0x05:
                  self._starten(s)
               elif s.zustand in (1, 2, 3):
                  s.zustand = 0; s.i = 0
         a[2] = m; a[3] = 0xF0
      elif befehl == 0x11:
         m = r[2]
         for s in self.schaechte:
            if m & (1 << s.nr):
               s.prog.update(typ=r[3], modus=r[4], kap=(r[5] << 8) | r[6], ilad=(r[7] << 8) | r[8],
                             ientl=(r[9] << 8) | r[10], u_lade=(r[11] << 8) | r[12], u_entl=(r[13] << 8) | r[14],
                             i_end=(r[15] << 8) | r[16], i_reduce=(r[17] << 8) | r[18], ruhe_laden=r[19],
                             zyklen=r[20], zyklusart=r[21], delta_peak=r[22], trickle=r[23] * 10,
                             u_restart=(r[24] << 8) | r[25], t_ab=r[26], zeit_ab=(r[27] << 8) | r[28],
                             ruhe_entl=r[29])
               s.geschrieben = True
         a[2] = m
      elif befehl in (0x63, 0x65):
         a[2] = 1
      else:
         return None
      a[19] = sum(a[:19]) & 0xFF
      return bytes(a)

   # ------------------------------------------------------------------ Transport für den Treiber / transport
   def transport(self, art="usb"):
      return _Transport(self, art)


class _Transport(object):
   # Mac-App 0.8.8 (M4): im Nachbau keine Pause nach dem USB-Start (Tests setzen sie bei Bedarf)
   # 0.8.8 (M4): no pause after a USB start in the emulator (tests set it when needed)
   ruhe_nach_start_s = 0.0

   def __init__(self, emu, art):
      self.emu = emu
      self.art = art

   def austausch(self, rahmen, befehl, antwort=True, pause_s=0.0):
      """Rahmen an den Nachbau geben; fehlt eine erwartete Antwort, gibt es denselben Fehler wie beim echten Gerät.
      passes a frame to the emulator; a missing expected reply raises the same error as with the real device."""
      from .alcrs232 import Rs232Error
      r = self.emu.usb(rahmen) if self.art == "usb" else self.emu.ble(rahmen)
      if not antwort:
         return None
      if r is None:
         raise Rs232Error("Keine Antwort vom MC3000-Emulator (0x%02X)" % befehl)
      return r

   def close(self):
      pass
