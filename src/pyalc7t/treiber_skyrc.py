# -*- coding: utf-8 -*-
# Mac-App 0.5.0: Treiber für das SkyRC MC3000 (USB-HID und Bluetooth LE)
# Mac app 0.5.0: driver for the SkyRC MC3000 (USB HID and Bluetooth LE)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Protokoll: Doku/Protokoll_SkyRC_MC3000.md (nur Protokolltatsachen aus mehreren Quellen, kein fremder Code).
# Protocol: Doku/Protokoll_SkyRC_MC3000.md (protocol facts from several sources only, no foreign code).
#
# Sicherheitsregeln, fest verdrahtet (nicht über die Treiberdatei änderbar):
# safety rules, hard-wired (cannot be changed through the driver file):
#   * Gesendet werden nur bekannte Befehle (Positivliste). USB 0x88 (Firmware-Update-Modus) wird NIE gesendet,
#     BLE 0x66 (Kalibrierung zurücksetzen) ist gesperrt, BLE 0x65 (Werksreset) nur mit bestaetigt=True.
#     only known commands are sent (allow list); USB 0x88 never, BLE 0x66 blocked, BLE 0x65 only when confirmed.
#   * USB-Start/-Stopp wirkt auf ALLE bereiten Schächte: nur nach usb_bestaetigen() (Rückfrage in der App).
#     USB start/stop affects ALL ready slots: only after usb_bestaetigen() (question in the app).
#   * Nach dem Programmschreiben startet der Treiber nie von selbst (die SkyRC-App tut das).
#     after writing a program the driver never starts by itself.
#   * Ein Akku je Schacht; Entladestrom höchstens 1,0 A; Erhaltungsladung höchstens 50 mA.
#     one cell per slot; discharge at most 1.0 A; trickle at most 50 mA.
#   * Mac-App 0.8.7 (S10): Temperaturen stehen beim MC3000 in der Systemeinheit (°C/°F). Intern rechnet die App
#     immer in °C; CUT TEMP wird in der Geräteeinheit gesendet (°F abgerundet, nie wärmer als die °C-Grenze).
#     Ist die Einheit unbekannt, wird kein Programm geschrieben und keine Temperatur als °C ausgegeben.
#     0.8.7 (S10): temperatures are in the system unit (°C/°F). Internally always °C; CUT TEMP is sent in the
#     device unit (°F rounded down, never warmer than the °C limit). Unit unknown → no program write, no °C output.
#
import math
import threading
import time

from .alccore import *
from .alcrs232 import Rs232Error
from . import treiberdatei

START = 0x0F
QUITTUNG_USB = 0xF0

# Befehle / commands
MESSWERTE = 0x55
KURVE = 0x56
VERSION_BLE = 0x57
SYSTEM_USB = 0x5A
PROGRAMM_LESEN = 0x5F
PROGRAMM_SCHREIBEN = 0x11
STARTEN = 0x05
STOPPEN = 0xFE
GRUNDDATEN = 0x61
GRUNDDATEN_SCHREIBEN = 0x63
WERKSRESET = 0x65
KALIBRIER_RESET = 0x66
UPDATE_MODUS = 0x88

# Positivlisten und Sperrliste / allow lists and block list
ERLAUBT_USB = frozenset({MESSWERTE, PROGRAMM_LESEN, PROGRAMM_SCHREIBEN, SYSTEM_USB, STARTEN, STOPPEN})
ERLAUBT_BLE = frozenset({MESSWERTE, KURVE, VERSION_BLE, GRUNDDATEN, GRUNDDATEN_SCHREIBEN, STARTEN, STOPPEN,
                         PROGRAMM_SCHREIBEN, WERKSRESET})
GESPERRT = {("usb", UPDATE_MODUS): "0x88 schaltet das MC3000 in den Firmware-Update-Modus – wird nie gesendet",
            ("ble", KALIBRIER_RESET): "0x66 löscht die Kalibrierung des MC3000 – gesperrt"}
NUR_MIT_RUECKFRAGE = {("ble", WERKSRESET): "0x65 setzt das MC3000 auf Werkseinstellungen zurück"}
SCHREIBEND = frozenset({PROGRAMM_SCHREIBEN, STARTEN, STOPPEN, GRUNDDATEN_SCHREIBEN, WERKSRESET})

USB_BESTAETIGUNG_S = 120.0       # so lange gilt eine Rückfrage zum USB-Start/-Stopp / validity of the confirmation
I_ENTL_MAX = 1.0                 # A, vorsichtig (H/A 2,0 A; Li über 1 A nur ein Schacht) / cautious
TRICKLE_MAX_MA = 50              # ⚠ A bis 300 mA, H 10–50 mA (+) / cautious

# Mac-App 0.8.7 (S10): Temperatureinheit des Geräts – 0 = °C, 1 = °F, None = unbekannt
# 0.8.7 (S10): device temperature unit – 0 = °C, 1 = °F, None = unknown
EINHEIT_C = 0
EINHEIT_F = 1
# Mac-App 0.8.8 (M2): Per USB schweigt das MC3000, solange die SkyRC-App per Bluetooth verbunden ist.
# 0.8.8 (M2): over USB the MC3000 stays silent while the SkyRC app is connected via Bluetooth.
USB_STUMM_TEXT = ("Keine Antwort vom MC3000 per USB – ist es per Bluetooth verbunden (SkyRC-App am Handy)? Dann "
                  "ist USB gesperrt: Bluetooth in der SkyRC-App trennen und erneut verbinden.")
# Mac-App 0.8.8 (M1): Rückvergleich nach dem Programmschreiben / read-back after writing a program
NICHT_UEBERNOMMEN_TEXT = ("Schacht %d: Das Gerät hat das Programm nicht übernommen (womöglich still auf Li-Ion-"
                          "Vorgaben zurückgesetzt) – nicht starten. Abweichend: %s. Bitte Programm neu schreiben.")
VERGLEICH_FELDER = (("typ", "Akkutyp", ""), ("modus", "Betriebsart", ""), ("ilad", "Ladestrom", " mA"),
                    ("ientl", "Entladestrom", " mA"), ("u_lade", "Ladeschluß", " mV"),
                    ("u_entl", "Entladeschluß", " mV"), ("kap", "Kapazitätsgrenze", " mAh"))
BEDIENMODUS = {0: "Advanced", 1: "Simple", 2: "Dummy"}      # Mac-App 0.8.8 (S33): 0x5A Byte 7, nur Anzeige


def programm_vergleich(soll, ist):
   """Mac-App 0.8.8 (M1): Liste der abweichenden Felder (Text) zwischen geschriebenem und zurückgelesenem
   Programmsatz; leer = gleich. / list of differing fields between written and read-back program; empty = equal."""
   ab = []
   for f, name, einh in VERGLEICH_FELDER:
      if f in soll and int(soll.get(f) or 0) != int(ist.get(f) or 0):
         ab.append("%s %s → %s%s" % (name, soll.get(f), ist.get(f), einh))
   return ab


EINHEIT_UNBEKANNT_TEXT = ("Temperatureinheit des MC3000 unbekannt – Abschalttemperatur wird nicht geschrieben, "
                          "darum wird kein Programm geschrieben. Bitte per USB verbinden oder die Firmware auf "
                          "1.14 oder neuer bringen (dann liest die App die Einheit per Bluetooth).")


def einheit_pruefen(e):
   """Nur 0 (°C) und 1 (°F) gelten, alles andere ist unbekannt (None). / only 0 and 1 are valid, else None."""
   return e if e in (EINHEIT_C, EINHEIT_F) else None


def f_nach_c(f):
   """°F → °C. / °F → °C."""
   return (float(f) - 32.0) * 5.0 / 9.0


def c_nach_f_ab(c):
   """°C → °F, abgerundet: der gesendete °F-Wert ist nie wärmer als die °C-Grenze (zur sicheren Seite).
   °C → °F rounded down: the °F value sent is never warmer than the °C limit (safe side)."""
   return int(math.floor(float(c) * 9.0 / 5.0 + 32.0 + 1e-9))


def geraetetemperatur_c(roh, einheit):
   """Temperatur in Systemeinheit → °C; bei unbekannter Einheit None (nie als °C ausgeben).
   temperature in system unit → °C; None when the unit is unknown (never output as °C)."""
   if roh is None:
      return None
   if einheit == EINHEIT_C:
      return float(roh)
   if einheit == EINHEIT_F:
      return round(f_nach_c(roh), 1)
   return None


class BefehlGesperrt(Rs232Error):
   """Ein gesperrter oder unbekannter Befehl sollte gesendet werden. / a blocked or unknown command."""


def fw_zahl(text):
   """Firmwaretext „1.12“ → (1, 12); leer oder unlesbar wird (0, 0).
   firmware text "1.12" → (1, 12); empty or unreadable gives (0, 0)."""
   try:
      a, b = str(text).strip().lstrip("Vv").split(".")[:2]
      return int(a), int(b)
   except Exception:
      return (0, 0)


def befehl_pruefen(art, befehl, bestaetigt=False):
   """Wirft BefehlGesperrt, wenn der Befehl nicht gesendet werden darf. / raise if the command must not be sent."""
   if (art, befehl) in GESPERRT:
      raise BefehlGesperrt(GESPERRT[(art, befehl)])
   erlaubt = ERLAUBT_USB if art == "usb" else ERLAUBT_BLE
   if befehl not in erlaubt:
      raise BefehlGesperrt("Befehl 0x%02X ist für %s nicht freigegeben" % (befehl, art.upper()))
   if (art, befehl) in NUR_MIT_RUECKFRAGE and not bestaetigt:
      raise BefehlGesperrt(NUR_MIT_RUECKFRAGE[(art, befehl)] + " – nur nach ausdrücklicher Rückfrage")


# ---------------------------------------------------------------------------- USB-Rahmen / USB frames
def usb_rahmen(befehl, daten=b""):
   """64-Byte-Anfrage: 0F LL Befehl 00 Daten… Summe(2..LL) FF FF, Rest 00; verbotene Befehle werden vorher abgewiesen.
   64-byte request with the same layout; forbidden commands are rejected first."""
   befehl_pruefen("usb", befehl, bestaetigt=True)
   daten = bytes(daten)
   ll = 3 + len(daten)
   kopf = bytes([START, ll, befehl, 0x00]) + daten
   summe = sum(kopf[2:]) & 0xFF
   r = kopf + bytes([summe, 0xFF, 0xFF])
   if len(r) > 64:
      raise ValueError("USB-Rahmen zu lang")
   return r + bytes(64 - len(r))


def usb_antwort(roh, befehl):
   """Antwort prüfen: 64 Byte, Byte 0 = Echo (0xF0 nach 0x11), Byte 63 = Summe 0..62. Gibt bytes zurück.
   check a reply; returns bytes."""
   r = bytes(roh or b"")
   if len(r) < 64:
      raise Rs232Error("USB-Antwort zu kurz (%d Byte)" % len(r))
   r = r[:64]
   if (sum(r[:63]) & 0xFF) != r[63]:
      raise Rs232Error("USB-Antwort mit falscher Prüfsumme")
   soll = QUITTUNG_USB if befehl == PROGRAMM_SCHREIBEN else befehl
   if r[0] != soll:
      raise Rs232Error("USB-Antwort 0x%02X statt 0x%02X" % (r[0], soll))
   return r


def _u16(r, i):
   return (r[i] << 8) | r[i + 1]


def _b16(x):
   x = max(0, min(0xFFFF, int(round(x))))
   return bytes([x >> 8, x & 0xFF])


def _t16(w):
   """Temperaturwort in 0,1 Grad, Bit 15 ist das Minuszeichen (Firmware 1.25/1.27).
   temperature word in 0.1 degree, bit 15 is the minus sign (firmware 1.25/1.27)."""
   t = (w & 0x7FFF) / 10.0
   return -t if w & 0x8000 else t


def messung_usb(r, fw=(1, 15), t_einheit=EINHEIT_C):
   """0x55-Antwort (64 Byte) → dict. Temperatur: & 0x7FFF, ×0,1 Grad in der Systemeinheit, unplausibel → None
   (Prüfpunkt). Mac-App 0.8.7 (S10): bei °F in °C umgerechnet, bei unbekannter Einheit None (Rohwert in t_akku_roh).
   0x55 reply → dict. 0.8.7: °F converted to °C, unknown unit → None (raw value in t_akku_roh)."""
   # Mac-App 0.8.7: laut Firmware 1.25/1.27 (statisch zerlegt, Recherche 26.12.) 0,1 Grad, Bit 15 = Minus, Wert in
   # der am Gerät eingestellten Einheit – für Akku- und Systemtemperatur.
   # 0.8.7: per firmware 1.25/1.27 (static analysis): 0.1 degree, bit 15 = minus, value in the charger's unit.
   roh = _t16(_u16(r, 14))
   t = geraetetemperatur_c(roh, t_einheit)
   roh_sys = _t16(_u16(r, 18))
   t_sys = geraetetemperatur_c(roh_sys, t_einheit)
   c = float(_u16(r, 12))
   if fw >= (1, 11):
      c += r[24] / 10.0
   d = dict(schacht=r[1], typ=r[2], modus=r[3], zyklus=r[4], zustand=r[5], zeit=max(0, _u16(r, 6) - 1),
            u=_u16(r, 8), i=_u16(r, 10), c=c, t_akku=t if t is not None and -20.0 <= t <= 120.0 else None,
            ri=_u16(r, 16), t_system=t_sys, t_akku_roh=roh, t_system_roh=roh_sys, t_einheit=t_einheit)
   if fw >= (1, 5):
      d.update(energie=_u16(r, 20) / 1000.0, leistung=_u16(r, 22) / 1000.0)
   if fw >= (1, 14):
      d["u_mittel"] = _u16(r, 25)
   return d


def programm_usb_lesen(r, fw=(1, 15)):
   """Antwort auf 0x5F (Programm eines Schachts) → dict mit den Einheiten mA, mV, mAh, min.
   reply to 0x5F (program of one slot) → dict with the units mA, mV, mAh, min."""
   d = dict(schacht=r[1], busy=r[2], typ=r[3], modus=r[4], kap=_u16(r, 5), ilad=_u16(r, 7), ientl=_u16(r, 9),
            u_entl=_u16(r, 11), u_lade=_u16(r, 13), i_end=_u16(r, 15), i_reduce=_u16(r, 17), zyklen=r[19],
            ruhe_laden=r[20], zyklusart=r[21], delta_peak=r[22], trickle=r[23] * 10, u_restart=_u16(r, 24),
            t_ab=r[26], zeit_ab=_u16(r, 27), t_einheit=r[29])
   if fw >= (1, 12):
      d.update(trickle_zeit=r[30], ruhe_entl=r[31])
   else:
      d.update(trickle_zeit=0, ruhe_entl=r[20])
   return d


def system_usb(r):
   """0x5A-Antwort → dict mit Firmware, Hardware, Kennung und Prüfung der Kennungssumme. / 0x5A reply."""
   kern = bytes(r[16:22]).decode("ascii", "replace")
   summe_ok = ((0x100 - sum(r[16:31])) & 0xFF) == r[31]
   return dict(programme=list(r[3:7]), bedienmodus=r[7], t_einheit=r[8], ton=r[9], kern=kern,
               fw=(r[27], r[28]), fw_text="%d.%02d" % (r[27], r[28]), hw="%.1f" % (r[29] / 10.0),
               kennung_ok=summe_ok, maschinen_id=bytes(r[16:32]).hex().upper())


def usb_programm(p, fw):
   """Daten des 0x11-Satzes (ab Byte 4) je nach Firmware: ≥ 1.12 32 Byte, sonst 29 Byte.
   data of the 0x11 record depending on firmware."""
   if fw >= (1, 12):
      d = (bytes([p["schacht"], p["typ"]]) + _b16(p["kap"]) + bytes([p["modus"]]) + _b16(p["ilad"]) +
           _b16(p["ientl"]) + _b16(p["u_entl"]) + _b16(p["u_lade"]) + _b16(p["i_end"]) + _b16(p["i_reduce"]) +
           bytes([p["zyklen"], p["ruhe_laden"], p["ruhe_entl"], p["zyklusart"], p["delta_peak"],
                  p["trickle"] // 10, p["trickle_zeit"], p["t_ab"]]) + _b16(p["zeit_ab"]) + _b16(p["u_restart"]))
      assert len(d) == 29           # Byte 4…32 (LL = 0x20)
   else:
      if p["kap"] > 25500:
         raise Rs232Error("Firmware bis 1.11: Kapazitätsgrenze höchstens 25 500 mAh")
      d = (bytes([p["schacht"], p["typ"], p["kap"] // 100, p["modus"]]) + _b16(p["ilad"]) + _b16(p["ientl"]) +
           _b16(p["u_entl"]) + _b16(p["u_lade"]) + _b16(p["i_end"]) + _b16(p["i_reduce"]) +
           bytes([p["zyklen"], p["ruhe_laden"], p["zyklusart"], p["delta_peak"], p["trickle"] // 10, p["t_ab"]]) +
           _b16(p["zeit_ab"]) + _b16(p["u_restart"]))
   return d


# ---------------------------------------------------------------------------- BLE-Rahmen / BLE frames
def ble_rahmen(befehl, daten=b"", bestaetigt=False):
   """BLE-Rahmen mit 20 Byte: 0F Befehl Daten[17] Summe(0..18 inkl. 0x0F).
   BLE frame of 20 bytes: 0F command data[17] checksum (0..18 incl. 0x0F)."""
   befehl_pruefen("ble", befehl, bestaetigt)
   daten = bytes(daten)[:17]
   r = bytes([START, befehl]) + daten + bytes(17 - len(daten))
   return r + bytes([sum(r) & 0xFF])


def ble_pruefen(r, befehl):
   """Prüft Länge, Startbyte, Prüfsumme und Befehlsecho einer BLE-Antwort; liefert die Bytes oder einen Fehler.
   checks length, start byte, checksum and command echo of a BLE reply; returns the bytes or raises."""
   r = bytes(r or b"")
   if len(r) < 20 or r[0] != START:
      raise Rs232Error("BLE-Antwort ungültig")
   if (sum(r[:19]) & 0xFF) != r[19] and befehl != VERSION_BLE:   # 0x57: Byte 19 keine gültige Summe (B)
      raise Rs232Error("BLE-Antwort mit falscher Prüfsumme")
   if r[1] != befehl:
      raise Rs232Error("BLE-Antwort 0x%02X statt 0x%02X" % (r[1], befehl))
   return r[:20]


def messung_ble(r, t_einheit=None):
   """0x55-Antwort (20 Byte) → dict; Temperatur ganze Grad in der Systemeinheit (A). Mac-App 0.8.7 (S10): bei °F
   in °C umgerechnet, bei unbekannter Einheit None (Rohwert in t_akku_roh). / 0x55 BLE reply; 0.8.7: °F → °C,
   unknown unit → None."""
   ri = _u16(r, 16)
   # Mac-App 0.8.7: einbytiger Wert ≥ 128 ist bei °C unplausibel (Recherche 26.12.) → keine Temperatur
   # 0.8.7: a single-byte value ≥ 128 is implausible in °C → no temperature
   t = None if (t_einheit == EINHEIT_C and r[15] >= 128) else geraetetemperatur_c(r[15], t_einheit)
   return dict(schacht=r[2], typ=r[3], modus=r[4], zyklus=r[5], zustand=r[6], zeit=_u16(r, 7), u=_u16(r, 9),
               i=_u16(r, 11), c=float(_u16(r, 13)), t_akku=t if t is not None and -20.0 <= t <= 120.0 else None,
               ri=0 if ri in (1, 0xFFFF) else ri, led=r[18], t_system=None, t_akku_roh=r[15], t_einheit=t_einheit)


def version_ble(r):
   return dict(kern=bytes(r[3:9]).hex(), fw=(r[14], r[15]), fw_text="%d.%02d" % (r[14], r[15]),
               hw="%.1f" % (r[16] / 10.0))


def ble_programm(p, maske):
   """Zwei 20-Byte-Rahmen für 0x11 per BLE (B3, A); Summe über alle 40 Byte (Byte 39 = 0 beim Summieren).
   two 20-byte frames for 0x11 via BLE; checksum over all 40 bytes."""
   befehl_pruefen("ble", PROGRAMM_SCHREIBEN)
   r = (bytes([START, PROGRAMM_SCHREIBEN, maske, p["typ"], p["modus"]]) + _b16(p["kap"]) + _b16(p["ilad"]) +
        _b16(p["ientl"]) + _b16(p["u_lade"]) + _b16(p["u_entl"]) + _b16(p["i_end"]) + _b16(p["i_reduce"]) +
        bytes([p["ruhe_laden"]]))
   r += bytes([p["zyklen"], p["zyklusart"], p["delta_peak"], p["trickle"] // 10]) + _b16(p["u_restart"]) + \
      bytes([p["t_ab"]]) + _b16(p["zeit_ab"]) + bytes([p["ruhe_entl"]])
   r += bytes(39 - len(r))
   r += bytes([sum(r) & 0xFF])
   assert len(r) == 40
   return r[:20], r[20:]


# ---------------------------------------------------------------------------- Transporte / transports
class HidTransport(object):
   """USB-HID über hidapi; VID 0 ist dort „alle“ – deshalb selbst filtern. Nur auf ausdrücklichen Wunsch geöffnet.
   USB HID via hidapi; VID 0 means "all" there – filter ourselves."""

   art = "usb"

   def __init__(self, pfad="auto", frist=1.2):
      """USB-HID-Gerät öffnen (auto = erstes MC3000); frist = Wartezeit auf eine Antwort in s.
      opens the USB HID device (auto = first MC3000); frist = time to wait for a reply in s."""
      # Mac-App 0.8.9: hid über hidhilfe laden (SIGILL beim Beenden) / load hid via hidhilfe (SIGILL at exit)
      from .hidhilfe import hid_laden
      hid = hid_laden()
      if hid is None:
         raise Rs232Error("hidapi fehlt (pip install hidapi) / hidapi missing")
      self.frist = frist
      if pfad in ("", "auto"):
         kand = geraete_usb()
         if not kand:
            raise Rs232Error("Kein SkyRC MC3000 am USB gefunden (VID 0000 / PID 0001)")
         pfad = kand[0]["pfad"]
      # Mac-App 0.8.8 (S2): Produkttext merken (nur zur Warnung) / remember the product string (warning only)
      self.produkt = next((k["produkt"] for k in geraete_usb() if k["pfad"] == pfad), "")
      self.dev = hid.device()
      self.dev.open_path(pfad.encode() if isinstance(pfad, str) else pfad)
      self.dev.set_nonblocking(False)

   def austausch(self, rahmen, befehl, antwort=True):
      """Rahmen senden (vorn Report-ID 0) und bis zur Frist auf die passende Antwort warten.
      sends the frame (report ID 0 in front) and waits up to the deadline for the matching reply."""
      self.dev.write(b"\x00" + bytes(rahmen))
      if not antwort:
         return None
      ende = time.monotonic() + self.frist
      while time.monotonic() < ende:
         r = self.dev.read(64, max(1, int((ende - time.monotonic()) * 1000)))
         if r and len(r) >= 64 and r[0] in (befehl, QUITTUNG_USB):
            return bytes(r)
      raise Rs232Error("Keine Antwort vom MC3000 (USB, Befehl 0x%02X)" % befehl)

   def close(self):
      """USB-Gerät schließen; Fehler dabei werden ignoriert. / closes the USB device; errors are ignored."""
      try:
         self.dev.close()
      except Exception:
         pass


def geraete_usb():
   """Alle HID-Geräte mit VID 0x0000 / PID 0x0001 (nur aufzählen, nichts öffnen). / enumerate only."""
   # Mac-App 0.8.9: hid über hidhilfe laden – die Gerätesuche läuft oft in einem HTTP-Thread (SIGILL beim Beenden)
   # load hid via hidhilfe – the device search often runs in an HTTP thread (SIGILL at exit)
   from .hidhilfe import hid_laden
   hid = hid_laden()
   if hid is None:
      return []
   erg = []
   for d in hid.enumerate():
      if d.get("vendor_id") == 0 and d.get("product_id") == 1:
         p = d.get("path")
         erg.append(dict(pfad=p.decode() if isinstance(p, bytes) else str(p), produkt=d.get("product_string") or "",
                         hersteller=d.get("manufacturer_string") or ""))
   return erg


class BleTransport(object):
   """Bluetooth LE über bleak in einem eigenen Ereignis-Thread. Nur ein Client zugleich (die SkyRC-App muß getrennt
   sein). Am Gerät ungeprüft. / Bluetooth LE via bleak in its own event thread; unverified on the device."""

   art = "ble"

   def __init__(self, adresse="auto", namen=("Charger", "SimpleBLEPeripheral", "HitecCharger"),
                dienst="0000ffe0-0000-1000-8000-00805f9b34fb", merkmal="0000ffe1-0000-1000-8000-00805f9b34fb",
                frist=2.0):
      """Eigene asyncio-Schleife in einem Hintergrund-Thread starten und das Gerät suchen/verbinden (bis 20 s).
      starts an own asyncio loop in a background thread and finds/connects the device (up to 20 s)."""
      import asyncio
      import bleak
      self.asyncio, self.bleak = asyncio, bleak
      self.merkmal = merkmal
      self.frist = frist
      self.puffer = []
      self.signal = threading.Event()
      self.loop = asyncio.new_event_loop()
      self.faden = threading.Thread(target=self.loop.run_forever, name="MC3000-BLE", daemon=True)
      self.faden.start()
      self.client = self._warten(self._verbinden(adresse, tuple(namen)), 20.0)

   def _warten(self, coro, frist):
      return self.asyncio.run_coroutine_threadsafe(coro, self.loop).result(frist)

   async def _verbinden(self, adresse, namen):
      """Gerät per Name suchen (bei „auto“), verbinden und Benachrichtigungen des Merkmals abonnieren.
      finds the device by name (for "auto"), connects and subscribes to the characteristic's notifications."""
      if adresse in ("", "auto"):
         dev = await self.bleak.BleakScanner.find_device_by_filter(lambda d, ad: (d.name or "") in namen, timeout=10.0)
         if dev is None:
            raise Rs232Error("Kein SkyRC MC3000 per Bluetooth gefunden (Namen %s)" % ", ".join(namen))
         adresse = dev
      c = self.bleak.BleakClient(adresse)
      await c.connect()
      await c.start_notify(self.merkmal, self._notify)
      return c

   def _notify(self, _merkmal, daten):
      self.puffer.append(bytes(daten))
      self.signal.set()

   def austausch(self, rahmen, befehl, antwort=True, pause_s=0.0):
      """rahmen: ein Rahmen oder Liste von Rahmen (0x11: zwei mit Pause). / one frame or a list of frames."""
      liste = rahmen if isinstance(rahmen, (list, tuple)) else [rahmen]
      self.puffer.clear(); self.signal.clear()
      for n, r in enumerate(liste):
         if n and pause_s:
            time.sleep(pause_s)
         self._warten(self.client.write_gatt_char(self.merkmal, bytes(r), response=False), self.frist)
      if not antwort:
         return None
      ende = time.monotonic() + self.frist
      while time.monotonic() < ende:
         for p in list(self.puffer):
            if len(p) >= 20 and p[0] == START and p[1] == befehl:
               return p[:20]
         self.signal.wait(0.05); self.signal.clear()
      raise Rs232Error("Keine Antwort vom MC3000 (Bluetooth, Befehl 0x%02X)" % befehl)

   def close(self):
      """Verbindung trennen und die Ereignisschleife anhalten. / disconnects and stops the event loop."""
      try:
         self._warten(self.client.disconnect(), 5.0)
      except Exception:
         pass
      self.loop.call_soon_threadsafe(self.loop.stop)


# ---------------------------------------------------------------------------- Treiber / driver
class Mc3000Treiber(object):
   """SkyRC MC3000; Anschluß „hid:auto“, „hid:<Pfad>“, „ble:auto“, „ble:<Adresse>“ oder „emulator:usb|ble“.
   SkyRC MC3000; port "hid:…", "ble:…" or "emulator:usb|ble"."""

   def __init__(self, device, modell="skyrc-mc3000", transport=None, beschreibung=None):
      """Treiber aus der Treiberdatei anlegen (noch nicht geöffnet); Abfragegrenzen kommen aus [schnittstelle].
      creates the driver from the driver file (not yet opened); polling limits come from [schnittstelle]."""
      self.__device__ = device
      self.b = beschreibung or treiberdatei.beschreibung(modell)
      self.modell = self.b.schluessel
      self.daten = getattr(self.b, "daten", {}) or {}
      sch = self.b.schnittstelle
      self.ABFRAGE_MIN_S = float(sch.get("abfrage_min_s", 0.5))
      self.ANTWORT_S = float(sch.get("antwort_s", 1.2))
      self.ble = self.daten.get("ble", {})
      self.tr = transport
      self._offen = transport is not None
      self.art = getattr(transport, "art", None) or ("ble" if str(device).startswith(("ble:", "emulator:ble")) else "usb")
      self.kennung = ""
      self.version = ""
      self.fw = (0, 0)
      self.seriennummer = ""           # Maschinen-ID nur als Kennung, nie ins Netz / machine id never sent anywhere
      # Mac-App 0.8.7 (S10): bis zum Lesen unbekannt (None) statt stillschweigend °C
      # 0.8.7 (S10): unknown (None) until read instead of silently °C
      self.t_einheit = None
      self._mess = {}                  # kanal → (Zeit, dict) / channel → (time, dict)
      self._prog = {}                  # kanal → (Zeit, dict) (USB 0x5F)
      self._stand = {}                 # zuletzt geschriebene Werte je Kanal / last written values per channel
      self._offen_werte = {}
      self._korrektur = {}
      self._usb_ok_bis = 0.0
      self._sperre = threading.RLock()
      # Mac-App 0.8.8: Sollstand je Schacht (geprüfter Programmsatz), Startsperre, Ruhe/Anlauf nach USB-Start
      # 0.8.8: target per slot (verified program), start lock, pause/run-up after a USB start
      self._soll = {}
      self._startsperre = {}
      self._ruhe_bis = 0.0
      self._anlauf_bis = 0.0
      self.bedienmodus = ""

   # ------------------------------------------------------------------ Verbindung / connection
   def isOpen(self):
      return self._offen

   def open(self):
      """Transport nach Anschlußtext wählen (Emulator, Bluetooth oder USB) und öffnen.
      chooses the transport by port text (emulator, Bluetooth or USB) and opens it."""
      d = str(self.__device__)
      try:
         if d.startswith("emulator:"):
            from .emulator_skyrc import Mc3000Emulator
            self.tr = Mc3000Emulator(zeitraffer=60.0).transport(self.art)
         elif d.startswith("ble:"):
            self.tr = BleTransport(d[4:] or "auto", self.daten.get("erkennung", {}).get("ble_namen", ["Charger"]),
                                   self.ble.get("dienst", "0000ffe0-0000-1000-8000-00805f9b34fb"),
                                   self.ble.get("merkmal", "0000ffe1-0000-1000-8000-00805f9b34fb"))
         else:
            self.tr = HidTransport(d[4:] if d.startswith("hid:") else "auto", self.ANTWORT_S)
         self.art = self.tr.art
         self._offen = True
      except Rs232Error:
         raise
      except Exception as e:
         raise Rs232Error("Kann das MC3000 an „%s“ nicht öffnen: %s" % (d, e))

   def close(self):
      """Transport schließen; danach gilt der Treiber in jedem Fall als geschlossen.
      closes the transport; afterwards the driver counts as closed in any case."""
      try:
         if self.tr is not None and hasattr(self.tr, "close"):
            self.tr.close()
      finally:
         self._offen = False

   def _austausch(self, befehl, daten=b"", antwort=True, bestaetigt=False):
      """Ein Befehl mit Antwort, unter Sperre (ein Befehl zugleich). Schreibende Befehle eines ungeprüften Treibers
      nur nach Freigabe für dieses Gerät.
      one command with reply, under a lock (one command at a time). Write commands of an unchecked driver only
      after unlock for this device."""
      if befehl in SCHREIBEND and getattr(self.b, "ungeprueft", False):
         from . import sammlungen
         if not sammlungen.schreiben_freigegeben(self.b, self.seriennummer):
            raise Rs232Error(sammlungen.sperrtext(self.b, self.seriennummer))
      with self._sperre:
         if self.art == "usb":
            # Mac-App 0.8.8 (M4): kurz nach einem USB-Start nicht abfragen / no polling right after a USB start
            warte = self._ruhe_bis - time.monotonic()
            if warte > 0 and befehl != STOPPEN:
               time.sleep(warte)
            try:
               r = self.tr.austausch(usb_rahmen(befehl, daten), befehl, antwort)
            except BefehlGesperrt:
               raise
            except Rs232Error as e:
               # Mac-App 0.8.8 (M2): keine Antwort per USB → womöglich Bluetooth verbunden
               # 0.8.8 (M2): no reply over USB → possibly connected via Bluetooth
               if "Keine Antwort" in str(e):
                  raise Rs232Error(USB_STUMM_TEXT)
               raise
            return usb_antwort(r, befehl) if antwort else None
         r = self.tr.austausch(ble_rahmen(befehl, daten, bestaetigt), befehl, antwort)
         return ble_pruefen(r, befehl) if antwort else None

   # ------------------------------------------------------------------ Kennung / identification
   def verbinden(self):
      """Kennung, Firmware und Temperatureinheit abfragen und auf Plausibilität prüfen.
      queries identity, firmware and temperature unit and checks them for plausibility."""
      if self.art == "usb":
         s = system_usb(self._austausch(SYSTEM_USB, b"\x00"))
         self.t_einheit = einheit_pruefen(s["t_einheit"])
         hinweis = "" if s["kennung_ok"] else "Kennungsprüfsumme stimmt nicht – ist das wirklich ein MC3000?"
         self.fw = s["fw"]
         # Mac-App 0.8.8 (S2): HID-Produkttext nur prüfen, bei Abweichung warnen / product string: warn only
         soll = str(self.daten.get("erkennung", {}).get("produkttext", "") or "")
         ist = getattr(self.tr, "produkt", None)
         if soll and ist is not None and ist != soll:
            hinweis += (" " if hinweis else "") + "USB-Produkttext „%s“ statt „%s“ – bitte melden." % (ist, soll)
         # Mac-App 0.8.8 (S33): Bedienmodus nur anzeigen / operating mode display only
         self.bedienmodus = BEDIENMODUS.get(s.get("bedienmodus"), "")
      else:
         s = version_ble(self._austausch(VERSION_BLE))
         hinweis = "Bluetooth: am echten Gerät ungeprüft; nur ein Bluetooth-Client zugleich (SkyRC-App trennen)."
         self.fw = s["fw"]
         # Mac-App 0.8.7 (S10): Temperatureinheit per Bluetooth erst ab FW 1.14 lesbar (0x61 Byte 2)
         # 0.8.7 (S10): temperature unit readable via Bluetooth only from FW 1.14 (0x61 byte 2)
         self.t_einheit = None
         try:
            self.t_einheit = einheit_pruefen(self.grunddaten()["t_einheit"])
         except Rs232Error:
            self.t_einheit = None
      if self.t_einheit is None:
         hinweis += (" " if hinweis else "") + ("Temperatureinheit unbekannt: Temperaturen werden nicht angezeigt, "
                                                "Programme werden nicht geschrieben.")
      elif self.t_einheit == EINHEIT_F:
         hinweis += (" " if hinweis else "") + "Gerät steht auf °F – die App rechnet in °C um."
      self.version = "FW %s, HW %s" % (s["fw_text"], s["hw"])
      self.kennung = "SkyRC MC3000"
      self.seriennummer = s.get("maschinen_id", "")
      if self.fw < (1, 12):
         hinweis += (" " if hinweis else "") + "Firmware vor 1.12: Programmsatz ohne getrennte Ruhezeiten."
      return dict(kennung=self.kennung, version=self.version, modell=self.b.name, kanaele=self.b.kanaele,
                  hinweis=hinweis)

   def read_ident(self):
      return self.kennung or self.b.name

   def read_version(self):
      return self.version

   # ------------------------------------------------------------------ Lesen / reading
   def messung(self, kanal, frisch=False):
      """Meßwerte eines Schachts; innerhalb ABFRAGE_MIN_S kommt der zwischengespeicherte Wert, damit das Gerät nicht
      zu oft gefragt wird. / readings of one slot; within ABFRAGE_MIN_S the cached value is returned so the device is
      not polled too often."""
      z = self._mess.get(kanal)
      if z and not frisch and time.monotonic() - z[0] < self.ABFRAGE_MIN_S:
         return z[1]
      try:
         d = None
         for _ in range(2):
            r = self._austausch(MESSWERTE, bytes([kanal - 1]))
            d = messung_usb(r, self.fw, self.t_einheit) if self.art == "usb" else messung_ble(r, self.t_einheit)
            # Mac-App 0.8.8 (S11): Schacht-Echo prüfen, einmal wiederholen / check the slot echo, retry once
            if d["schacht"] == kanal - 1:
               break
         else:
            raise Rs232Error("MC3000 antwortet für Schacht %d statt %d" % (d["schacht"] + 1, kanal))
      except BefehlGesperrt:
         raise
      except Rs232Error:
         # Mac-App 0.8.8 (M4): im Anlauf nach einem USB-Start Zeitüberschreitungen still verwerfen
         # 0.8.8 (M4): during the run-up after a USB start, drop timeouts silently
         if z and time.monotonic() < self._anlauf_bis:
            return z[1]
         raise
      self._mess[kanal] = (time.monotonic(), d)
      return d

   def programm(self, kanal, frisch=False):
      """Schachtprogramm (nur USB, 0x5F); per BLE das zuletzt geschriebene. / slot program (USB only)."""
      if self.art != "usb":
         return dict(self._stand.get(kanal, {}))
      z = self._prog.get(kanal)
      if z and not frisch and time.monotonic() - z[0] < 5.0:
         return z[1]
      d = programm_usb_lesen(self._austausch(PROGRAMM_LESEN, bytes([kanal - 1])), self.fw)
      self._prog[kanal] = (time.monotonic(), d)
      return d

   def _typ(self, code):
      return self.b.typ_nach_code(code)

   def _app_prog(self, typcode, modus):
      """Gerätemodus je Akkutyp → Programmnummer der App (laut Treiberdatei). / device mode per type → app program."""
      t = self._typ(typcode)
      for app, c in ((t or {}).get("betriebsarten") or {}).items():
         if c == modus:
            return treiberdatei.PROGRAMM_APP.get(app, PROG_UNKNOWN)
      return PROG_UNKNOWN

   def read_Progr(self, kanal):
      m = self.messung(kanal)
      return self._app_prog(m["typ"], m["modus"])

   def read_AnzZellen(self, kanal):
      return 1

   def read_AKTyp(self, kanal):
      t = self._typ(self.messung(kanal)["typ"])
      return treiberdatei.AKKUTYP_APP.get(t["app"], AKKU_TYP_NIMH) if t else AKKU_TYP_NIMH

   def read_CNenn(self, kanal):
      """Nennkapazität in Ah: zuerst der eigene Stand, sonst das Programm im Gerät, bei Fehler 0.
      rated capacity in Ah: own state first, else the program in the device, 0 on error."""
      st = self._stand.get(kanal)
      if st and st.get("nenn"):
         return st["nenn"] / 1000.0
      try:
         return self.programm(kanal).get("kap", 0) / 1000.0
      except Rs232Error:
         return 0.0

   def read_ILad(self, kanal):
      """Ladestrom in A aus dem Programm, bei Fehler 0. / charge current in A from the program, 0 on error."""
      try:
         return self.programm(kanal).get("ilad", 0) / 1000.0
      except Rs232Error:
         return 0.0

   def read_IEntl(self, kanal):
      """Entladestrom in A aus dem Programm, bei Fehler 0. / discharge current in A from the program, 0 on error."""
      try:
         return self.programm(kanal).get("ientl", 0) / 1000.0
      except Rs232Error:
         return 0.0

   def read_KanStatus(self, kanal):
      return KSTAT_AKTIV if self.messung(kanal)["zustand"] in (1, 2, 3) else KSTAT_INAKTIV

   def read_AkStatus(self, kanal):
      """Akkuzustand der App aus dem Schachtzustand (≥128 Fehler, 4 fertig: voll oder leer je nach Programm).
      app battery state from the slot state (≥128 error, 4 finished: full or empty depending on the program)."""
      m = self.messung(kanal)
      z = m["zustand"]
      if z >= 128:
         return AKSTAT_FEHLER
      if z == 4:
         return AKSTAT_AKKU_LEER if self._app_prog(m["typ"], m["modus"]) == PROG_ENTLADEN else AKSTAT_AKKU_VOLL
      if z in (1, 2, 3):
         return AKSTAT_AKKU_ANG
      return AKSTAT_AKKU_ANG if m["u"] >= 200 else AKSTAT_KEIN_AKKU

   def leer_unsicher(self, kanal, m=None):
      """Mac-App 0.8.8 (M3): True, wenn ein USB-Schacht im Ruhezustand eine Spannung im Leerschacht-Bereich (ab Werk
      0,2–1,2 V) ohne Strom meldet – dann ist „Akku eingelegt“ unsicher. Bluetooth meldet leer 0 V (immer False).
      True when a USB slot at rest reports a voltage in the empty-slot range without current."""
      if self.art != "usb":
         return False
      m = m or self.messung(kanal)
      lo, hi = [float(x) for x in self.daten.get("kanaele", {}).get("usb_leer_unsicher_v", [0.2, 1.2])]
      return m["zustand"] == 0 and not m["i"] and lo * 1000 <= m["u"] < hi * 1000

   def read_IRichtg(self, kanal):
      z = self.messung(kanal)["zustand"]
      return STRR_LADEN if z == 1 else (STRR_ENTLADEN if z == 2 else STRR_UNDEF)

   def read_Mess(self, kanal):
      """Wie ALC 7000: [U in mV, I in mA, C in 10 mAh]. / as ALC 7000."""
      m = self.messung(kanal)
      return [m["u"], m["i"], int(round(m["c"] / 10.0))]

   def zustand_text(self, kanal):
      z = self.messung(kanal)["zustand"]
      # Mac-App 0.8.8 (S27): nicht belegte Werte ≥ 128 = „unbekannter Fehler“ / unlisted values ≥ 128 = unknown error
      t = str(self.daten.get("zustaende", {}).get(str(z), "fehler:unbekannter Fehler (%d)" % z if z >= 128 else ""))
      return t.split(":", 1)[1] if t.startswith("fehler:") else t

   def temperaturen(self, frisch=False):
      ts = [z[1].get("t_akku") for z in self._mess.values() if z[1].get("t_akku") is not None]
      sy = [z[1].get("t_system") for z in self._mess.values() if z[1].get("t_system") is not None]
      if not ts and not sy:
         return None
      return dict(akku=max(ts) if ts else None, kuehler=max(sy) if sy else None, trafo=None)

   # ------------------------------------------------------------------ Schreiben / writing
   def _vormerken(self, kanal, feld, wert):
      self._offen_werte.setdefault(kanal, {})[feld] = wert

   def write_AKTyp(self, kanal, typ, chemie=""):
      """Akkutyp für den Schacht vormerken; unbekannte Typen oder zu alte Firmware werden abgewiesen.
      notes the battery type for the slot; unknown types or too old firmware are rejected."""
      g = self.b.typ_nach_app(typ, chemie)
      if g is None:
         raise Rs232Error("Akkutyp „%s“ kann das %s nicht laden" % (dict_akku_typ.get(typ, typ), self.b.name))
      ab = self._typ(g).get("ab_firmware")
      if ab and self.fw != (0, 0) and self.fw < fw_zahl(ab):
         raise Rs232Error("Akkutyp „%s“ braucht Firmware %s oder neuer" % (self._typ(g)["name"], ab))
      self._vormerken(kanal, "typ", g)

   def write_AnzZellen(self, kanal, n):
      if int(n) > 1:
         raise Rs232Error("Das MC3000 lädt einen Akku je Schacht")

   def write_CNenn(self, kanal, ah):
      self._vormerken(kanal, "nenn", int(round(float(ah) * 1000)))

   def write_ILad(self, kanal, a):
      self._vormerken(kanal, "ilad", int(round(float(a) * 1000)))

   def write_IEntl(self, kanal, a):
      self._vormerken(kanal, "ientl", int(round(float(a) * 1000)))

   def programmsatz(self, kanal, programm, werte):
      """App-Werte → vollständiger Programmsatz (Einheiten mA/mV/mAh/min) mit vorsichtigen Vorgaben.
      app values → complete program record with cautious defaults."""
      t = self._typ(werte.get("typ", self.b.akkutypen[0]["code"]))
      app = next((a for a, c in treiberdatei.PROGRAMM_APP.items() if c == programm), None)
      ba = t.get("betriebsarten") or {}
      if app not in ba:
         raise Rs232Error("Programm „%s“ gibt es beim MC3000 für %s nicht" % (dict_programme.get(programm, programm), t["name"]))
      ni = t["app"] in ("nimh", "nicd", "eneloop")
      li = t["app"] in ("liion", "lifepo4", "li435", "lto")
      nenn = int(werte.get("nenn", 0))
      ilad = int(werte.get("ilad", 0)); ientl = int(werte.get("ientl", 0))
      if app != "entladen" and not ilad:
         raise Rs232Error("Ladestrom fehlt")
      if app in ("entladen", "test", "zyklisch") and not ientl:
         raise Rs232Error("Entladestrom fehlt")
      ilad = ilad or 50; ientl = ientl or 50
      kap = 0
      if nenn:
         kap = nenn if app == "formieren" else min(50000, ((nenn * 12 // 10) + 99) // 100 * 100)
      u_lade = int(round(float(t.get("u_lager" if app == "lagern" else "u_lade_vorgabe", 0)) * 1000))
      u_entl = int(round(float(t.get("u_entl_vorgabe", 0)) * 1000))
      zeit = 0
      if app in ("laden", "lagern", "entladen") and nenn:
         strom = ientl if app == "entladen" else ilad
         zeit = min(1440, int(nenn / float(strom) * 60 * 1.5) + 1)
      t_ab = self.cut_temp_geraet()
      p = dict(schacht=kanal - 1, typ=int(t["code"]), modus=int(ba[app]), kap=kap, ilad=ilad, ientl=ientl,
               u_entl=u_entl, u_lade=u_lade,
               # TERMINATION: Li 10 % des Ladestroms (10–50 mA), sonst AUS (= Ladestrom) (A, D)
               i_end=max(10, min(50, ilad // 10)) if li or t["app"] == "nizn" else ilad,
               i_reduce=ientl,                       # = Entladestrom → AUS (A, D)
               zyklen=max(1, min(99, int(werte.get("zyklen", 2)))) if app == "zyklisch" else 1,
               ruhe_laden=10, ruhe_entl=10,
               zyklusart=(0 if app == "formieren" else 1),
               delta_peak=int(t.get("delta_peak_mv", 0)) if ni else 0,
               trickle=0, trickle_zeit=0, u_restart=0, t_ab=t_ab,
               zeit_ab=0 if app == "formieren" else zeit)
      # Mac-App 0.8.8 (B5): Spannungen nie außerhalb der Typgrenzen (Fehler in der Treiberdatei abfangen)
      # 0.8.8 (B5): voltages never outside the type limits (catch driver-file errors)
      grenz = spannung_grenzen_fehler(t, p, app)
      if grenz:
         raise Rs232Error(grenz)
      if werte.get("trickle"):
         if not ni or t.get("ohne_erhaltung"):
            raise Rs232Error("Erhaltungsladung nur für NiMH/NiCd/Eneloop")
         p["trickle"] = min(int(werte["trickle"]) // 10 * 10, TRICKLE_MAX_MA)
         p["trickle_zeit"] = 1
      return p

   def cut_temp_geraet(self):
      """CUT TEMP in der Geräteeinheit (Mac-App 0.8.7, S10). Intern °C (20–70); bei °F abgerundet, also nie wärmer
      als die °C-Grenze; bei unbekannter Einheit Rs232Error (kein Programm ohne wirksame Temperaturabschaltung).
      CUT TEMP in the device unit (0.8.7, S10); °F rounded down; unknown unit → Rs232Error."""
      tg = self.daten.get("kanaele", {})
      lo, hi = [int(x) for x in tg.get("temp_abschaltung", [20, 70])]
      c = int(tg.get("temp_abschaltung_vorgabe", 45))
      if not lo <= c <= hi:
         raise Rs232Error("Abschalttemperatur %d °C außerhalb %d–%d °C" % (c, lo, hi))
      if self.t_einheit == EINHEIT_C:
         return c
      if self.t_einheit == EINHEIT_F:
         f = c_nach_f_ab(c)
         f_lo, f_hi = int(math.ceil(lo * 9.0 / 5.0 + 32.0 - 1e-9)), c_nach_f_ab(hi)
         if not f_lo <= f <= f_hi:      # z. B. 20 °C → 68 °F, unter 68 °F wäre AUS / below 68 °F would be OFF
            raise Rs232Error("Abschalttemperatur %d °F außerhalb %d–%d °F" % (f, f_lo, f_hi))
         return f
      raise Rs232Error(EINHEIT_UNBEKANNT_TEXT)

   def write_Progr(self, kanal, programm):
      """Programm in den Schacht schreiben – vorher stoppen (nur BLE: Maske), danach NIE selbst starten.
      write the program into the slot; never start afterwards."""
      werte = dict(self._stand.get(kanal, {}))
      werte.update(self._offen_werte.pop(kanal, {}))
      if "typ" not in werte:
         werte["typ"] = self.messung(kanal)["typ"]
      if self.messung(kanal, frisch=True)["zustand"] in (1, 2, 3):
         raise Rs232Error("Schacht %d arbeitet noch – erst beenden" % kanal)
      p = self.programmsatz(kanal, programm, werte)
      if self.art == "usb":
         if self.programm(kanal, frisch=True).get("busy"):
            raise Rs232Error("Schacht %d ist belegt – erst beenden" % kanal)
         # Mac-App 0.8.8 (M1): bis der Rückvergleich stimmt, ist der Start dieses Schachts gesperrt
         # 0.8.8 (M1): start of this slot is locked until the read-back matches
         self._startsperre[kanal] = "Schacht %d: Programm wird noch geschrieben bzw. geprüft – nicht starten." % kanal
         self._soll.pop(kanal, None)
         fehler = None
         try:
            self._austausch(PROGRAMM_SCHREIBEN, usb_programm(p, self.fw if self.fw != (0, 0) else (1, 12)))
         except BefehlGesperrt:
            raise
         except Rs232Error as e:
            fehler = e                 # Zeitüberschreitung: trotzdem zurücklesen / timeout: read back anyway
         self.rueckvergleich(kanal, p, fehler)
      else:
         maske = 1 << (kanal - 1)
         self._austausch(STOPPEN, bytes([maske]))
         time.sleep(float(self.ble.get("stopp_vor_programm_ms", 500)) / 1000.0)
         r1, r2 = ble_programm(p, maske)
         if getattr(self.b, "ungeprueft", False):
            from . import sammlungen
            if not sammlungen.schreiben_freigegeben(self.b, self.seriennummer):
               raise Rs232Error(sammlungen.sperrtext(self.b, self.seriennummer))
         with self._sperre:
            q = self.tr.austausch([r1, r2], PROGRAMM_SCHREIBEN, True, float(self.ble.get("programm_pause_ms", 50)) / 1000.0)
         q = ble_pruefen(q, PROGRAMM_SCHREIBEN)
         if q[2] != maske:
            raise Rs232Error("Quittung für falschen Schacht (Maske %d)" % q[2])
         # Kein Selbststart (selbststart_nach_programm = false) / no self-start
      werte["nenn"] = werte.get("nenn", 0)
      if self.art != "usb":
         self._soll[kanal] = p
      self._stand[kanal] = werte
      self._prog.pop(kanal, None)
      self._mess.pop(kanal, None)
      self._korrektur[kanal] = ""

   def rueckvergleich(self, kanal, p, fehler=None):
      """Mac-App 0.8.8 (M1): Programmsatz nach dem USB-Schreiben zurücklesen (0x5F) und mit dem Gesendeten
      vergleichen. Stimmt er, wird er als Sollstand gemerkt und die Startsperre aufgehoben; sonst bleibt der Schacht
      gesperrt und es kommt eine klare Fehlermeldung (das MC3000 setzt unzulässige Werte still auf Li-Ion-Vorgaben).
      0.8.8 (M1): read back the program after a USB write and compare; on mismatch the slot stays locked."""
      try:
         ist = self.programm(kanal, frisch=True)
      except Rs232Error as e:
         text = "Schacht %d: Programm ließ sich nach dem Schreiben nicht zurücklesen (%s) – nicht starten." % (
            kanal, fehler or e)
         self._startsperre[kanal] = text
         raise Rs232Error(text)
      ab = programm_vergleich(p, ist)
      if ab:
         text = NICHT_UEBERNOMMEN_TEXT % (kanal, ", ".join(ab))
         self._startsperre[kanal] = text
         raise Rs232Error(text)
      self._soll[kanal] = dict(p)
      self._startsperre.pop(kanal, None)
      return True

   def startsperre(self, kanal):
      """Mac-App 0.8.8 (M1): Sperrtext für den Schacht oder "". / lock text for the slot or ""."""
      return self._startsperre.get(kanal, "")

   def _fremd_oder_falsch(self, k):
      """Mac-App 0.8.8 (M1/M2): Prüft den Programmsatz eines bereiten Schachts gegen den gemerkten Sollstand.
      Liefert (art, text): ("ok", ""), ("fremd", …) ohne Sollstand, ("falsch", …) bei Abweichung.
      checks a ready slot's program against the remembered target."""
      soll = self._soll.get(k)
      try:
         ist = self.programm(k, frisch=True)
      except Rs232Error as e:
         return "fremd", "Schacht %d (Programm nicht lesbar: %s)" % (k, e)
      if soll is None:
         t = self._typ(ist.get("typ"))
         return "fremd", "Schacht %d (fremdes Programm, nicht von dieser App geschrieben: %s)" % (
            k, (t or {}).get("name", "Typ %s" % ist.get("typ")))
      ab = programm_vergleich(soll, ist)
      if ab:
         return "falsch", NICHT_UEBERNOMMEN_TEXT % (k, ", ".join(ab))
      return "ok", ""

   def ruhe_warnung(self, kanal, m=None, t=None):
      """Mac-App 0.8.8 (B5): Ruhespannung paßt nicht zum Akkutyp – Text oder "". Ni-Typen über 2,0 V, Li-Typen
      zwischen 0,3 V und 2,0 V (tiefentladen oder falscher Typ). Nur im Ruhezustand.
      resting voltage does not fit the battery type – text or ""."""
      try:
         m = m or self.messung(kanal)
      except Rs232Error:
         return ""
      if m["zustand"] != 0:
         return ""
      if t is None:
         st = self._soll.get(kanal) or {}
         t = self._typ(st.get("typ", m.get("typ")))
      if not t:
         return ""
      u = m["u"] / 1000.0
      ni = t["app"] in ("nimh", "nicd", "eneloop", "nizn", "ram")
      li = t["app"] in ("liion", "lifepo4", "li435", "lto", "naion")
      if ni and u > 2.0:
         return "Schacht %d: %s V paßt nicht zu %s (über 2,0 V – Lithium-Akku eingelegt?)" % (kanal, _z(u), t["name"])
      if li and 0.3 < u < 2.0 and not self.leer_unsicher(kanal, m):
         return "Schacht %d: %s V paßt nicht zu %s (unter 2,0 V – tiefentladen oder Ni-Akku?)" % (
            kanal, _z(u), t["name"])
      return ""

   # USB: Start/Stopp betrifft alle bereiten Schächte / USB start/stop affects all ready slots
   def start_rueckfrage(self, kanal, starten=True):
      """Text für die Rückfrage vor einem USB-Start/-Stopp; bei Bluetooth nur, wenn es eine Warnung gibt
      (Mac-App 0.8.8: Ruhespannung paßt nicht zum Akkutyp). / question text before a start/stop."""
      warn = []
      if starten:
         w = self.ruhe_warnung(kanal)
         if w:
            warn.append(w)
      if self.art != "usb":
         return ("Achtung:\n• " + "\n• ".join(warn) + "\nTrotzdem starten?") if warn else ""
      andere = []
      for k in range(1, self.b.kanaele + 1):
         try:
            m = self.messung(k)
         except Rs232Error:
            continue
         if starten and self.leer_unsicher(k, m):
            # Mac-App 0.8.8 (M3): per USB meldet ein leerer Schacht ≈ 1 V / an empty slot reports ≈ 1 V over USB
            warn.append("Schacht %d möglicherweise leer (%s V ohne Strom – per USB meldet auch ein leerer Schacht "
                        "etwa 1 V)" % (k, _z(m["u"] / 1000.0)))
            if k != kanal:
               andere.append("Schacht %d (möglicherweise leer)" % k)
            continue
         if k == kanal:
            continue
         if starten and m["zustand"] == 0 and m["u"] >= 200:
            art, text = self._fremd_oder_falsch(k)
            andere.append(text if art == "fremd" else "Schacht %d (Akku eingelegt, bereit)" % k)
            w = self.ruhe_warnung(k, m)
            if w:
               warn.append(w)
         if not starten and m["zustand"] in (1, 2, 3):
            andere.append("Schacht %d (läuft)" % k)
      if starten:
         t = ("Über USB startet das MC3000 immer ALLE bereiten Schächte gleichzeitig – einzeln geht es nur per "
              "Bluetooth.\n")
         t += ("Mit Schacht %d starten auch: %s.\n" % (kanal, ", ".join(andere))) if andere else \
            "Zur Zeit ist kein anderer Schacht bereit.\n"
         if warn:
            t += "Achtung:\n• " + "\n• ".join(warn) + "\n"
      else:
         t = "Über USB stoppt das MC3000 immer ALLE Schächte gleichzeitig.\n"
         t += ("Mit Schacht %d stoppen auch: %s.\n" % (kanal, ", ".join(andere))) if andere else \
            "Zur Zeit läuft kein anderer Schacht.\n"
      return t + "Fortfahren?"

   def usb_bestaetigen(self):
      self._usb_ok_bis = time.monotonic() + USB_BESTAETIGUNG_S

   def write_KanAktivieren(self, kanal, aktion):
      if aktion and self._startsperre.get(kanal):
         raise Rs232Error(self._startsperre[kanal])
      if self.art == "usb":
         # Start nur nach Rückfrage; Stopp immer (Sicherheitsabbruch geht vor) / start only when confirmed; stop always
         if aktion and time.monotonic() > self._usb_ok_bis:
            raise Rs232Error("USB-Start startet alle bereiten Schächte – bitte in der App bestätigen")
         self._usb_ok_bis = 0.0
         if aktion:
            # Mac-App 0.8.8 (M1/2): vor dem Start alle bereiten Schächte mit dem gemerkten Stand vergleichen; ein von
            # der App geschriebener, aber abweichender Satz sperrt den Start (fremde stehen in der Rückfrage).
            # 0.8.8: compare all ready slots with the remembered target; a mismatching own record blocks the start.
            for k in range(1, self.b.kanaele + 1):
               try:
                  m = self.messung(k, frisch=True)
               except Rs232Error:
                  continue
               if m["zustand"] != 0 or (k != kanal and m["u"] < 200):
                  continue
               art, text = self._fremd_oder_falsch(k)
               if art == "falsch" or (k == kanal and art == "fremd" and k in self._stand):
                  self._startsperre[k] = text
                  raise Rs232Error(text)
         self._austausch(STARTEN if aktion else STOPPEN, b"", antwort=False)
         if aktion:
            # Mac-App 0.8.8 (M4): kurz nicht abfragen, Anlauf abwarten / pause polling, wait for the run-up
            kd = self.daten.get("kanaele", {})
            jetzt = time.monotonic()
            self._ruhe_bis = jetzt + float(getattr(self.tr, "ruhe_nach_start_s", kd.get("usb_ruhe_nach_start_s", 4)))
            self._anlauf_bis = jetzt + float(max(kd.get("anlauf_laden_s", 20), kd.get("anlauf_entladen_s", 45)))
      else:
         if aktion:
            # Mac-App 0.8.8 (M5): nach „fertig“ oder Fehler erst stoppen – kein automatischer Stopp
            # 0.8.8 (M5): after "done" or an error stop first – no automatic stop
            z = self.messung(kanal, frisch=True)["zustand"]
            if z == 4 or z >= 128:
               raise Rs232Error("Schacht %d ist %s – erst stoppen (am Gerät oder mit Stopp), dann neu starten." % (
                  kanal, "fertig" if z == 4 else "im Fehlerzustand"))
         self._austausch(STARTEN if aktion else STOPPEN, bytes([1 << (kanal - 1)]))
      self._mess.clear()

   def alle_stoppen(self):
      """Mac-App 0.8.8 (Punkt 9): alle Schächte stoppen. Bluetooth: Maske 0x0F, danach jeden Schacht lesen und
      noch laufende einzeln stoppen. Liefert die Liste der Schächte, die danach noch laufen (leer = alle aus).
      stop all slots; BLE: mask 0x0F, then read each slot and stop running ones one by one."""
      if self.art == "usb":
         self._austausch(STOPPEN, b"", antwort=False)
         self._mess.clear()
         return []
      self._austausch(STOPPEN, bytes([0x0F]))
      self._mess.clear()
      laeuft = []
      for k in range(1, self.b.kanaele + 1):
         try:
            if self.messung(k, frisch=True)["zustand"] in (1, 2, 3):
               self._austausch(STOPPEN, bytes([1 << (k - 1)]))
               self._mess.pop(k, None)
               if self.messung(k, frisch=True)["zustand"] in (1, 2, 3):
                  laeuft.append(k)
         except Rs232Error:
            laeuft.append(k)
      return laeuft

   def korrektur_text(self, kanal):
      return self._korrektur.pop(kanal, "")

   # BLE-Systembefehle (ab FW 1.14) / BLE system commands (from FW 1.14)
   def grunddaten(self):
      """Systemeinstellungen des Geräts lesen (nur Bluetooth, erst ab der Firmware aus der Treiberdatei).
      reads the device's system settings (Bluetooth only, from the firmware named in the driver file)."""
      if self.art != "ble":
         raise Rs232Error("Grunddaten nur per Bluetooth")
      if self.fw < fw_zahl(self.ble.get("system_ab_fw", "1.14")):
         raise Rs232Error("Grunddaten erst ab Firmware %s" % self.ble.get("system_ab_fw", "1.14"))
      r = self._austausch(GRUNDDATEN)
      return dict(t_einheit=r[2], ton=r[3], display=r[4], schoner=r[5], luefter=r[6], u_eingang_min=_u16(r, 7))

   def werksreset(self, bestaetigt=False):
      """Nur mit bestaetigt=True (Rückfrage in der App). / only with bestaetigt=True."""
      if self.art != "ble" or self.fw < fw_zahl(self.ble.get("system_ab_fw", "1.14")):
         raise Rs232Error("Werksreset nur per Bluetooth ab Firmware 1.14")
      r = self._austausch(WERKSRESET, b"", True, bestaetigt=bestaetigt)
      return r[2] == 1

   # ------------------------------------------------------------------ Grenzen / limits
   def kanalgrenze(self, k, unenn, laden=True):
      g = self.b.grenzen.get(k) or {}
      return float(g.get("i_laden", 3.0)) if laden else min(I_ENTL_MAX, float(g.get("i_entladen", I_ENTL_MAX)))

   def nachbar(self, k):
      return None

   def endstufen_paar(self, k):
      return None

   def start_pruefen(self, kanal):
      """Prüft vor dem Start, ob Akkutyp, Firmware und Werte zum Gerät passen; liefert Fehlertext oder leer.
      checks before starting whether type, firmware and values fit the device; returns error text or empty."""
      m = ""
      nr = getattr(kanal, "kanalnummer", 1)
      code = self.b.typ_nach_app(kanal.AKTyp)
      t = self._typ(code) if code is not None else None
      if t is None:
         return "Das %s kennt den Akkutyp „%s“ nicht.\n" % (self.b.name, dict_akku_typ.get(kanal.AKTyp, "?"))
      if kanal.AnzZellen and kanal.AnzZellen > 1:
         m += "Das MC3000 lädt einen Akku je Schacht (eingestellt: %d Zellen).\n" % kanal.AnzZellen
      # Mac-App 0.8.8 (M1): Startsperre nach mißlungenem Rückvergleich / start lock after a failed read-back
      if self._startsperre.get(nr):
         m += self._startsperre[nr] + "\n"
      # Mac-App 0.8.8 (B5): Programm im Gerät (USB 0x5F) gegen die Typgrenzen und den gewählten Akkutyp prüfen
      # 0.8.8 (B5): check the device program (USB 0x5F) against the type limits and the selected type
      if self.art == "usb":
         try:
            ist = self.programm(nr, frisch=True)
         except Rs232Error:
            ist = None
         if ist is not None:
            ti = self._typ(ist.get("typ"))
            if ti is None:
               m += "Im Gerät steht ein unbekannter Akkutyp (%s) – Programm neu schreiben.\n" % ist.get("typ")
            else:
               if ti["code"] != t["code"]:
                  m += "Im Gerät steht %s, gewählt ist %s – Programm neu schreiben.\n" % (ti["name"], t["name"])
               g = spannung_grenzen_fehler(ti, ist)
               if g:
                  m += "Programm im Gerät: %s.\n" % g
      u = float(getattr(kanal, "UMess", 0) or 0)
      if u > 5.0:
         m += "Spannung über 5,0 V – unzulässig.\n"
      if u and u > float(t.get("u_lade_max", 5.0)) + 0.05:
         m += "Akkuspannung %s V über dem Ladeschluß von %s.\n" % (_z(u), t["name"])
      kd = self.daten.get("kanaele", {})
      lo, hi = (kd.get("kapazitaet") or [[0.1, 50.0]])[0]
      if kanal.CNenn and not lo - 1e-9 <= kanal.CNenn <= hi + 1e-9:
         m += "Nennkapazität außerhalb %s–%s Ah.\n" % (_z(float(lo)), _z(float(hi)))
      for wert, art, laden in ((kanal.ILad, "Ladestrom", True), (kanal.IEntl, "Entladestrom", False)):
         if not wert:
            continue
         if wert < 0.05 - 1e-6:
            m += "%s unter 0,05 A.\n" % art
         g = self.kanalgrenze(nr, 0, laden)
         if wert > g + 0.0005:
            m += "%s größer %s A.\n" % (art, _z(g))
      un = float(t.get("u_nenn", 1200)) / 1000.0
      if kanal.ILad and un * kanal.ILad > 50.0:
         m += "Ladeleistung über 50 W.\n"
      # Mac-App 0.8.8 (S22): Ladeleistung aller Schächte zusammen (leistung_gemeinsam, 50 W) – dieser Schacht mit
      # u_lade_max × Ladestrom (vorsichtig), die übrigen mit der gemessenen Ladeleistung
      # 0.8.8 (S22): charging power of all slots together – this slot with u_lade_max × current, others measured
      lg = (kd.get("leistung_gemeinsam") or [{}])[0]
      if kanal.ILad and lg.get("va"):
         p = float(t.get("u_lade_max", un)) * kanal.ILad
         for k in lg.get("kanaele", range(1, self.b.kanaele + 1)):
            z = self._mess.get(k)
            if k != nr and z and z[1]["zustand"] == 1:
               p += z[1]["u"] / 1000.0 * z[1]["i"] / 1000.0
         if p > float(lg["va"]) + 0.01:
            m += "Ladeleistung aller Schächte zusammen %s W über %s W.\n" % (_z(round(p, 1)), _z(float(lg["va"])))
      if kanal.IEntl:
         p = un * kanal.IEntl
         for k in range(1, self.b.kanaele + 1):
            z = self._mess.get(k)
            if k != nr and z and z[1]["zustand"] == 2:
               p += z[1]["u"] / 1000.0 * z[1]["i"] / 1000.0
         wmax = float(kd.get("entladeleistung_gemeinsam_w", 15.0))
         if p > wmax + 0.01:
            m += "Entladeleistung aller Schächte zusammen %s W über %s W.\n" % (_z(round(p, 1)), _z(wmax))
      return m


def spannung_grenzen_fehler(t, p, app=None):
   """Mac-App 0.8.8 (B5): Lade-/Entladeschluß eines Programmsatzes (mV) gegen die Grenzen des Akkutyps prüfen.
   Das MC3000 selbst schützt nicht (es setzt Fehlwerte still auf Li-Ion-Vorgaben) – die App ist die einzige Sicherung.
   Liefert Fehlertext oder "". / check charge/discharge end voltages against the type limits; text or ""."""
   if not t:
      return ""
   m = []
   ul, ue = int(p.get("u_lade") or 0), int(p.get("u_entl") or 0)
   umax = int(round(float(t.get("u_lade_max", 0)) * 1000))
   umin = int(round(float(t.get("u_entl_min", 0)) * 1000))
   if ul and umax and ul > umax:
      m.append("Ladeschluß %s V über %s V (Höchstwert für %s)" % (_z(ul / 1000.0), _z(umax / 1000.0), t["name"]))
   if ue and umin and ue < umin:
      m.append("Entladeschluß %s V unter %s V (Mindestwert für %s)" % (_z(ue / 1000.0), _z(umin / 1000.0), t["name"]))
   if ul and ue and ue >= ul:
      m.append("Entladeschluß %s V nicht unter dem Ladeschluß %s V" % (_z(ue / 1000.0), _z(ul / 1000.0)))
   return "; ".join(m)


def _z(x):
   return ("%.3f" % x).rstrip("0").rstrip(".").replace(".", ",") if isinstance(x, float) else str(x)


# Schreibende Methoden über die gemeinsame Schreibsperre / write methods through the shared write lock
def _sperren():
   from .treiber import _schreibsperre
   for n in [n for n in dir(Mc3000Treiber) if n.startswith("write_")]:
      setattr(Mc3000Treiber, n, _schreibsperre(getattr(Mc3000Treiber, n)))


_sperren()
