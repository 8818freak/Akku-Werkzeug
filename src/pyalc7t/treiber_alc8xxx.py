# -*- coding: utf-8 -*-
# Mac-App 3.0: Treiber für die ELV-Ladegeräte mit USB-Protokoll (38400 Bd 8E1, STX/ETX)
# Mac app 3.0: driver for the ELV chargers with USB protocol (38400 Bd 8E1, STX/ETX)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later. Eigene Umsetzung; kein fremder Code.
# Own implementation; no third-party code.
#
# Protokollquellen (alle von ELV veröffentlicht) / protocol sources (all published by ELV):
#  [A] ALC 8500-2 Expert Bedienungsanleitung (Ausgabe 09/2008 ff., hier 16-09), Kap. 18
#      „Schnittstellenprotokoll“ – Rahmen, Parameter p/P, a/A, d/D, m, t, v, g/G, h/H, j/J, L.
#  [B] ELVjournal 1/2006, „Akku-Lade-Center ALC 8000/ALC 8500 Expert, Teil 7“ – gleiches
#      Protokoll für Firmware < 2.00 (p-Antwort endet mit <Anzahl Blocks>, P ohne Vollfaktor,
#      D ohne Vollfaktor/Funktionsfreigabe), Kennbuchstaben der Modellvarianten b/c/d/e.
#  [C] ELVjournal 3/2009, „ChargeEasy für das ALC 3000 PC, Teil 2“ – Firmware ≥ 2.00 für
#      ALC 3000 PC (g), ALC 8500-2 (h), ALC 8000 (i), ALC 5000 Mobile (j); Befehl u
#      (Mac-App 0.8.8: 9 Byte Firmware + 2 Byte Status + 10 Byte Seriennummer, Mitschnitt FW 2.01;
#      [C] nannte 10 + 2 + 10); A-Befehl mit Programmcode
#      (00 Laden, 02 Entladen … 0E Auffrischen, 01 Beenden); i (Ringspeicher-Index), L.
#  Ergänzend / additionally: mikrocontroller.net, Thread 98438 (2008: Kennungsabfrage 02 75 03 = „u“,
#  38400 8E1 bestätigt) und Thread 485982 (2019/2020: Binärformat, L-Antwort „l“).
#  Abgeglichen mit / cross-checked with: ELV ChargeProfessional 3.0.1 (Meßwert m = U 2 Byte,
#  I 2 Byte, C 4 Byte, big-endian; U 1 mV, I 0,1 mA, C 1/10000 mAh je Digit; CSV-Export
#  „Nr;U in V;I in mA;C in mAh“).
#  Das Projekt „ALC-Dashboard“ (Rainer Weninger, Apache 2.0 + Commons Clause) wurde nur gelesen,
#  um Abweichungen der Firmware 2.08 zu kennen (m je Kanal, a-Antwort ohne Befehlsbyte);
#  daraus wurde kein Code übernommen.
#  The "ALC-Dashboard" project (Rainer Weninger, Apache 2.0 + Commons Clause) was only read to learn
#  about firmware 2.08 deviations; no code was taken from it.
#
# AM ECHTEN GERÄT UNGETESTET – bitte Rückmeldung. / UNTESTED ON REAL HARDWARE – feedback welcome.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import re
import time
import serial

from .alccore import *
from .alcrs232 import Rs232Error, _rohlog

STX, ETX, ENQ = 0x02, 0x03, 0x05

# Mac-App 3.1: Akkutypen, Programme, Kanalgrenzen, Varianten und Byte-Layouts stehen in den
# Treiberdateien (pyalc7t/treiber/*.toml, siehe treiberdatei.py). Hier bleibt nur die Logik der
# Protokollfamilie „elv-stx“ (Rahmen, Ablauf, Datenlogger).
# Mac app 3.1: battery types, programs, channel limits, variants and byte layouts live in the
# driver files; only the logic of the "elv-stx" protocol family stays here.
from . import treiberdatei
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


def _standard():
   """Eingebaute Beschreibung des ALC 8500-2 (Vorgabe für Sätze ohne Gerät, z. B. in Tests).
   Built-in ALC 8500-2 description (default for records without a device, e.g. in tests)."""
   b = treiberdatei.beschreibung("alc8500-2")
   if b is None:
      b = treiberdatei.laden(treiberdatei.os.path.join(treiberdatei.eingebaut_ordner(), "alc8500-2.toml"))
   return b


def typ_name(code, b=None):
   """Liefert den Namen eines Akkutyp-Codes. / returns the name of a battery type code."""
   t = (b or _standard()).typ_nach_code(code) if code is not None else None
   return t["name"] if t else "–"


def stufe_art(s):
   """Ordnet die Ladestufe ([A] Tabelle 4) einer Art zu: 'leerlauf' | 'pause' | 'entladen' | 'laden' | 'erhaltung' |
   'entl_ende' | 'notaus'. / maps the charge stage to a category (ranges of the stage byte)."""
   if s is None or s <= 0x0A:
      return "leerlauf"
   if s <= 0x2D:
      return "pause"
   if s <= 0x37:
      return "entladen"
   if s <= 0x6E:
      return "laden"
   if s <= 0xA0:
      return "erhaltung"
   if s <= 0xC8:
      return "entl_ende"
   return "notaus"


# Mac-App 0.9.3.1: Katalogtexte (str-Wert deutsch, landen in gespeicherten Meldungen) / catalogue texts (str value German)
STUFE_TEXT = {s: _T.KText("c_treiber_alc8xxx.stufe_" + s) for s in ("leerlauf", "pause", "entladen", "laden", "erhaltung",
                                                                     "entl_ende", "notaus")}

def kodieren(nutz):
   """Nutzdaten in einen Rahmen packen (Ersetzung nach [A] Tabelle 3).
   Pack payload into a frame (substitution as in [A] table 3)."""
   r = bytearray([STX])
   for b in nutz:
      if b in (STX, ETX, ENQ):
         r += bytes([ENQ, b + 0x10])
      else:
         r.append(b)
   r.append(ETX)
   return bytes(r)


def dekodieren(rahmen):
   """Inhalt zwischen STX und ETX zurückübersetzen. / Undo the substitution of a frame body."""
   r = bytearray(); esc = False
   for b in rahmen:
      if esc:
         r.append((b - 0x10) & 0xFF); esc = False
      elif b == ENQ:
         esc = True
      else:
         r.append(b)
   return bytes(r)


def u16(b, i):
   return b[i] * 256 + b[i + 1]


def u32(b, i):
   return ((b[i] * 256 + b[i + 1]) * 256 + b[i + 2]) * 256 + b[i + 3]


def p16(v):
   v = max(0, min(0xFFFF, int(round(v))))
   return bytes([v >> 8, v & 0xFF])


def p32(v):
   v = max(0, min(0xFFFFFFFF, int(round(v))))
   return bytes([(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF])


def temperatur(v):
   """0,01 °C je Digit; ABE0h = kein Fühler; negative Werte mit Offset 9C40h ([A] Tabelle 4).
   0.01 °C per digit; ABE0h = no sensor; negative values with offset 9C40h."""
   if v is None or v == 0xABE0 or v == 0xFFFF:
      return None
   if v >= 0x9C40:
      return -(v - 0x9C40) / 100.0
   return v / 100.0


class _SatzObjekt(object):
   """Gemeinsame Grundlage: Felder aus einem Satz der Treiberdatei als Attribute.
   Common base: fields of a driver-file record as attributes."""
   SATZ = ""

   def __init__(self, **kw):
      for f in self.FELDER:
         setattr(self, f, kw.get(f))

   @classmethod
   def _satz(cls, b=None):
      return (b or _standard()).saetze[cls.SATZ]

   def als_dict(self):
      return {f: getattr(self, f) for f in self.FELDER}


class KanalParameter(_SatzObjekt):
   """Inhalt einer p-Antwort / content of a p reply (Layout: saetze.kanal)."""
   FELDER = ("kanal", "akkunr", "typ", "zellen", "ientl", "ilad", "kap", "prog", "iform", "pause", "flags",
             "messende", "vollfaktor")
   SATZ = "kanal"

   @classmethod
   def aus_antwort(cls, b, beschreibung=None):
      """Baut die Kanalparameter aus einer p-Antwort. / builds the channel parameters from a p reply."""
      # b ohne Befehlsbuchstaben / b without the command letter
      satz = cls._satz(beschreibung)
      if len(b) < satz.laenge(neu=False) - 2:
         raise Rs232Error(_T.t("vm093j.fe_059", "de") % len(b))
      return cls(**satz.lesen(b, neu=True))

   def als_befehl(self, mit_vollfaktor, beschreibung=None):
      """Nutzdaten für den P-Befehl; ungültiger Vollfaktor wird 250 (= aus).
      Payload for the P command; an invalid full factor becomes 250 (= off)."""
      satz = (beschreibung or _standard()).saetze["kanal_befehl"]
      w = self.als_dict()
      vf = self.vollfaktor
      w["vollfaktor"] = vf if vf is not None and (10 <= vf <= 150 or vf == 250) else 250
      w["flags"] = (self.flags or 0) & 0xFF
      return satz.schreiben(w, neu=mit_vollfaktor)


# Mac-App 0.8.8 (G30): Zeichensatz für Akkunamen in der Gerätedatenbank (ELV-Anleitung): a–z A–Z 0–9 . - / ö ä ü ß
# und Leerzeichen, höchstens 9 Zeichen. Großumlaute werden klein, „_“ wird „-“, alles andere fällt weg.
# 0.8.8 (G30): character set for battery names in the device database; at most 9 characters.
DB_NAME_ZEICHEN = set(_T.kennung("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-/öäüß "))
DB_NAME_ERSATZ = {"Ä": "ä", "Ö": "ö", "Ü": "ü", "_": "-", "ẞ": "ß", ",": "."}


def db_name(name, laenge=9):
   """Akkunamen auf den erlaubten Zeichensatz der Gerätedatenbank bringen. / clean a name for the device database."""
   t = "".join(DB_NAME_ERSATZ.get(c, c) for c in str(name or ""))
   return "".join(c for c in t if c in DB_NAME_ZEICHEN)[:laenge].rstrip()


class DatenbankEintrag(_SatzObjekt):
   """Speicherplatz der Akku-Datenbank im Gerät (d/D, Layout: saetze.datenbank).
   Slot of the battery database inside the device."""
   FELDER = ("platz", "name", "typ", "zellen", "kap", "ientl", "ilad", "pause", "flags", "vollfaktor", "freigabe")
   SATZ = "datenbank"

   @classmethod
   def aus_antwort(cls, b, neu, beschreibung=None):
      """Baut einen Datenbankeintrag aus einer d-Antwort. / builds a database entry from a d reply."""
      satz = cls._satz(beschreibung)
      if len(b) < satz.laenge(neu=False):
         raise Rs232Error(_T.t("vm093j.fe_034", "de") % len(b))
      return cls(**satz.lesen(b, neu=neu))

   def als_befehl(self, neu, beschreibung=None):
      """Nutzdaten für den D-Befehl; Name wird auf den Gerätezeichensatz gebracht, fehlende Werte als FFh.
      Payload for the D command; the name is cleaned for the device, missing values become FFh."""
      satz = self._satz(beschreibung)
      w = self.als_dict()
      w["name"] = db_name(self.name)                # Mac-App 0.8.8 (G30)
      if w.get("typ") is None:
         w["typ"] = 0xFF
      vf = self.vollfaktor
      w["vollfaktor"] = vf if vf is not None and (10 <= vf <= 150 or vf == 250) else 250
      if w.get("freigabe") is None:
         w["freigabe"] = 0xFF
      return satz.schreiben(w, neu=neu)


# Konfigurationsbyte j (Beleuchtung/Töne) – für den Einstellungsdialog
# ACHTUNG Widerspruch: [A] Maske 07h Beleuchtung, 08h Alarmton, 10h Tastenton; [C] 10h/20h für die Töne.
# Die App folgt [A] und zeigt das Byte zusätzlich roh an. / CAUTION: sources disagree on the tone bits.
TON_ALARM, TON_TASTEN = 0x08, 0x10
# Beleuchtungsdauer im Konfigurationsbyte (Maske 07h) / backlight duration in the config byte
BELEUCHTUNG = {0: "aus", 1: "an", 2: "1 min", 3: "5 min", 4: "10 min", 5: "30 min", 6: "60 min"}


class Alc8xxxTreiber(object):
   """Treiber mit der Schnittstelle von cls_rs232 (siehe treiber.py). Kanalnummern 1-basiert wie in
   der App; im Rahmen 0-basiert ([C]: „aufgedruckte Kanalnummer − 1“, ALC 3000 PC immer 0).
   Driver with the cls_rs232 interface (see treiber.py). Channel numbers 1-based as in the app;
   0-based in the frame."""

   BAUD = 38400
   TIMEOUT = 0.3
   ANTWORT_S = 2.5        # Wartezeit auf eine Antwort / time to wait for a reply
   START_S = 12.0         # A-Befehl: „kann einige Sekunden dauern“ ([A] 18.2)

   def __init__(self, device, modell="alc8500-2", seriell=None, beschreibung=None):
      self.__device__ = device
      # Mac-App 3.1: alles Gerätespezifische aus der Treiberdatei / everything device-specific from the driver file
      self.b = beschreibung or treiberdatei.beschreibung(modell) or _standard()
      self.modell = self.b.schluessel
      sch = self.b.schnittstelle
      self.BAUD = int(sch.get("baud", self.BAUD))
      self.ANTWORT_S = float(sch.get("antwort_s", self.ANTWORT_S))
      self.START_S = float(sch.get("start_s", self.START_S))
      self.ser = seriell          # für Tests: fertiges Objekt mit read/write / for tests: ready object
      self._offen = seriell is not None
      self.neu = True             # Protokoll FW ≥ 2.00 / protocol FW ≥ 2.00
      self.variante = ""
      self.kennung = ""
      self.version = ""
      self.seriennummer = ""
      self._p = {}                # letzte Kanalparameter je Kanal / last channel parameters per channel
      self._stufe = {}            # letzte Ladestufe / last charge stage
      self._richtung = {}         # letzte Stromrichtung (für Pausen) / last current direction (for pauses)
      self._u = {}                # letzte Spannung / last voltage
      self._neu_p = {}            # vorgemerkte Werte bis write_Progr / pending values until write_Progr
      self._korrektur = {}
      self._tempcache = (-1000.0, None)

   # ------------------------------------------------------------------ Verbindung / connection
   def isOpen(self):
      return self._offen

   def open(self):
      """Öffnet die serielle Schnittstelle mit den Werten der Treiberdatei (Vorgabe 38400 8E1).
      Opens the serial port with the values of the driver file (default 38400 8E1)."""
      try:
         sch = self.b.schnittstelle
         self.ser = serial.Serial(port=self.__device__, baudrate=self.BAUD,
                                  parity={"E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}.get(sch.get("paritaet", "E"), serial.PARITY_NONE),
                                  bytesize=int(sch.get("datenbits", 8)), stopbits=int(sch.get("stopbits", 1)),
                                  timeout=self.TIMEOUT, write_timeout=2, rtscts=False, dsrdtr=False)
         # Mac-App 0.9.3: Lebenszeichen für die Verbindungswache / sign of life for the connection watchdog
         from .alcrs232 import io_beobachten
         io_beobachten(self.ser)
         self._offen = True
         time.sleep(0.3)
      except Exception:
         raise Rs232Error(_T.t("vm093j.fe_208", "de") % self.__device__)

   def close(self):
      """Schließt die Schnittstelle; danach gilt sie immer als geschlossen. / closes the port; it is always marked closed."""
      try:
         if self.ser is not None:
            self.ser.close()
      except Exception:
         raise Rs232Error(_T.t("vm093j.fe_070", "de"))
      finally:
         self._offen = False

   def _lesen_rahmen(self, frist):
      """Bis zum nächsten vollständigen Rahmen lesen. Gibt (Inhalt, roh) zurück; NAK -> (None, roh).
      Read up to the next complete frame. Returns (body, raw); NAK -> (None, raw)."""
      roh = bytearray(); drin = False; inhalt = bytearray()
      ende = time.monotonic() + frist
      while time.monotonic() < ende:
         c = self.ser.read(1)
         if not c:
            continue
         roh += c
         b = c[0]
         if not drin:
            if b == STX:
               drin = True; inhalt = bytearray()
            elif b in (0x04, 0x15):     # EOT/NAK ohne Rahmen / without frame
               return None, bytes(roh)
            continue
         if b == ETX:
            d = dekodieren(inhalt)
            if len(d) == 1 and d[0] in (0x04, 0x15):     # Ablehnung im Rahmen (mc.net 485982: 02 04 03)
               return None, bytes(roh)
            return d, bytes(roh)
         if b == STX:
            inhalt = bytearray(); continue
         inhalt.append(b)
      raise Rs232Error(_T.t("vm093j.fe_100", "de"))

   def anfrage(self, nutz, erwartet=None, frist=None, versuche=3):
      """Befehl senden und die passende Antwort liefern (ohne Befehlsbuchstaben), bis zu „versuche“ Mal.
      Send a command and return the matching reply (without command letter), up to "versuche" tries."""
      erwartet = erwartet or chr(nutz[0]).lower()
      frist = frist or self.ANTWORT_S
      # Mac-App 3.4: Großbuchstaben = Schreib-/Startbefehle; bei ungeprüftem heruntergeladenem Treiber erst
      # nach Freigabe je Gerät. / upper case = write/start commands; unverified downloaded drivers need an unlock.
      if 65 <= nutz[0] <= 90 and getattr(self.b, "ungeprueft", False):
         from . import sammlungen
         if not sammlungen.schreiben_freigegeben(self.b, self.seriennummer):
            raise Rs232Error(sammlungen.sperrtext(self.b, self.seriennummer))
      letzter = _T.t("c_treiber_alm.keine_antwort", "de")
      for versuch in range(versuche):
         t0 = time.monotonic()
         try:
            self.ser.reset_input_buffer()
         except Exception:
            pass
         rahmen = kodieren(nutz)
         try:
            self.ser.write(rahmen)
         except Exception:
            raise Rs232Error(_T.t("vm093j.fe_068", "de"))
         try:
            d, roh = self._lesen_rahmen(frist)
         except Rs232Error as e:
            letzter = e.value; d, roh = None, b""
         _rohlog("%s [%s] %s -> %s  [tx %s | rx %s] %.2fs" % (
            time.strftime("%H:%M:%S"), self.modell, chr(nutz[0]), "-" if not d else chr(d[0]),
            rahmen.hex(" "), roh.hex(" "), time.monotonic() - t0))
         if d and chr(d[0]) == erwartet:
            return d[1:]
         if d is None and roh:
            letzter = _T.t("c_treiber_alc8xxx.nak", "de")
         elif d:
            letzter = _T.t("c_treiber_alc8xxx.unerwartete_antwort", "de") % chr(d[0])
         time.sleep(0.15)
      raise Rs232Error(_T.t("vm093j.fe_024", "de") % (chr(nutz[0]), letzter))

   # ------------------------------------------------------------------ Kennung / identification
   def verbinden(self):
      """Kennung abfragen (u), Modell/Firmware/Seriennummer merken und nur lesend Kanalindex und Satzlängen prüfen.
      Query the identification (u), store model/firmware/serial and check channel index and record lengths read-only."""
      d = self.anfrage(b"u")
      roh = bytes(d)
      text = bytes(x for x in roh if 32 <= x < 127).decode("ascii", "replace")
      if not text:
         raise Rs232Error(_T.t("vm093j.fe_046", "de"))
      buchst = text[0]
      var = self.b.variante(buchst)
      if not var:
         raise Rs232Error(_T.t("vm093j.fe_109", "de") % text)
      name, neu = var["name"], bool(var.get("fw2"))
      if var.get("abgelehnt"):
         raise Rs232Error("%s: %s" % (name, var["abgelehnt"]))
      self.variante = buchst
      self.neu = neu
      # FW ≥ 2: 9 Byte Firmware, 2 Byte Upgrade-Status, 10 Byte Seriennummer (ChargeProfessional
      # DeviceParams.setUpgrade; 3.0 las hier fälschlich 10 + 2 + 10; Mac-App 0.8.8: bestätigt durch Mitschnitt
      # FW 2.01). FW < 2: 9 + 10 ([B]).
      # FW ≥ 2: 9 bytes firmware, 2 bytes upgrade status, 10 bytes serial number. FW < 2: 9 + 10.
      self.upgrade_status = None
      if neu and len(roh) >= 21:
         fw = roh[:9]; sn = roh[11:21]; self.upgrade_status = u16(roh, 9)
      else:
         fw = roh[:9]; sn = roh[9:19]
      self.version = bytes(x for x in fw if 32 <= x < 127).decode("ascii", "replace").strip()
      self.seriennummer = bytes(x for x in sn if 32 <= x < 127).decode("ascii", "replace").strip()
      kan = self.b.kanaele
      erlaubt = self.b.erkennung.get("kennbuchstaben", [])
      # DE: Mac-App 0.9.3 (N4): Der Name kam bisher immer aus der Variantentabelle des Kennbuchstabens („h“ →
      #     „ALC 8500-2 Expert“). Abgeleitete Treiber (basiert_auf, z. B. Voltcraft, robbe) erben diese Tabelle;
      #     paßt der Kennbuchstabe zum gewählten Treiber, gilt deshalb dessen Name (ohne Klammerzusatz wie
      #     „(Conrad 200850)“). Bei fremdem Kennbuchstaben bleibt der Name des gemeldeten Geräts (Hinweis unten).
      # EN: Mac app 0.9.3 (N4): the name always came from the variant table of the identification letter ("h" →
      #     "ALC 8500-2 Expert"). Derived drivers (basiert_auf, e.g. Voltcraft, robbe) inherit that table; if the
      #     letter fits the chosen driver, its name is used (without a bracket suffix such as "(Conrad 200850)").
      #     With a foreign letter the name of the reported device stays (notice below).
      name = self._anzeigename(buchst, name, erlaubt)
      self.kennung = name
      hinweis = ""
      if buchst not in erlaubt:
         hinweis = _T.t("c_treiber_alc8xxx.falsches_modell", "de") % (self.b.name, name, buchst)
      # Mac-App 0.8.8 (G36): Kanalindex 1–3 nur lesend prüfen – „p“ mit Index 0 sollte abgelehnt werden (NAK)
      # 0.8.8 (G36): check the 1–3 channel index read-only – "p" with index 0 should be refused (NAK)
      self.index_hinweis = ""
      if self.b.kanal_im_rahmen == "nummer":
         try:
            self.anfrage(bytes([ord("p"), 0]), versuche=1)
            self.index_hinweis = _T.t("c_treiber_alc8xxx.kanalindex_unklar", "de")
         except Rs232Error:
            self.index_hinweis = ""            # erwartet: NAK / expected: NAK
         if self.index_hinweis:
            hinweis += (" " if hinweis else "") + self.index_hinweis
      # Mac-App 0.8.8 (G32): 1. Generation (FW < 2, Kennung b/c/e): Längen von p/d nur lesend gegenprüfen
      # (Mitschnitt FW 1.x, LogView-Forum 2005: p = Kanal + 19, d = 23 Byte). / read-only length cross-check.
      self.satz_hinweis = ""
      if not neu and buchst in ("b", "c", "e"):
         try:
            lp = len(self.anfrage(bytes([ord("p"), self._k(1)]), versuche=1))
            ld = len(self.anfrage(bytes([ord("d"), 0]), versuche=1))
            satz_ok = (lp, ld) == (20, 23)
            self.satz_hinweis = (_T.t("c_treiber_alc8xxx.saetze_wie_belegt", "de") % (lp, ld)) if satz_ok else \
               (_T.t("c_treiber_alc8xxx.saetze_anders", "de") % (lp, ld))
         except Rs232Error as e:
            satz_ok = False
            self.satz_hinweis = _T.t("c_treiber_alc8xxx.satzlaengen_nicht", "de") % e
         if not satz_ok:
            hinweis += (" " if hinweis else "") + self.satz_hinweis
      return dict(kennung=name, version="FW %s, Serien-Nr. %s" % (self.version, self.seriennummer or "?"),
                  modell=name, kanaele=kan, hinweis=hinweis)

   def _anzeigename(self, buchst, name, erlaubt):
      """Mac-App 0.9.3 (N4): Gerätename nach dem Verbinden – bei abgeleitetem Treiber und passendem Kennbuchstaben
      der Name des gewählten Treibers, sonst der Name aus der Variantentabelle.
      0.9.3 (N4): device name after connecting – with a derived driver and a fitting letter the chosen driver's
      name, else the name from the variant table."""
      daten = getattr(self.b, "daten", None) or {}
      if buchst in erlaubt and daten.get("basis") and self.b.name:
         eigen = re.sub(r"\s*\([^()]*\)\s*$", "", self.b.name).strip()
         return eigen or self.b.name
      return name

   def read_ident(self):
      return self.kennung or self.b.name

   def read_version(self):
      return self.version

   # ------------------------------------------------------------------ Hilfen / helpers
   def _k(self, kanal):
      """Kanalnummer der App → Index im Rahmen (je nach Gerät). / app channel number → index in the frame."""
      # Mac-App 0.8.8 (G36): "nummer" = aufgedruckte Nummer (ALC 8000, Index 1–3) / printed number
      if self.b.kanal_im_rahmen == "nummer":
         return kanal
      return 0 if self.b.kanal_im_rahmen == "null" else kanal - 1

   def _params(self, kanal, frisch=False):
      """Kanalparameter aus dem Zwischenspeicher, bei Bedarf frisch per p gelesen.
      Channel parameters from the cache, read fresh via p when needed."""
      if frisch or kanal not in self._p:
         d = self.anfrage(bytes([ord("p"), self._k(kanal)]))
         self._p[kanal] = KanalParameter.aus_antwort(d, self.b)
      return self._p[kanal]

   def kanalparameter(self, kanal):
      return self._params(kanal, frisch=True)

   def _stufe_lesen(self, kanal):
      """Ladestufe per a lesen und die Stromrichtung daraus ableiten (Pausen behalten die letzte).
      Read the charge stage via a and derive the current direction (pauses keep the last one)."""
      d = self.anfrage(bytes([ord("a"), self._k(kanal)]))
      # Antwort: Kanal, Ladestufe / reply: channel, stage
      s = d[1] if len(d) >= 2 else (d[0] if d else 0)
      self._stufe[kanal] = s
      art = stufe_art(s)
      if art in ("laden", "erhaltung"):
         self._richtung[kanal] = STRR_LADEN
      elif art == "entladen":
         self._richtung[kanal] = STRR_ENTLADEN
      elif art == "leerlauf":
         self._richtung[kanal] = STRR_UNDEF
      return s

   def stufe(self, kanal):
      return self._stufe.get(kanal)

   def stufe_text(self, kanal):
      return STUFE_TEXT.get(stufe_art(self._stufe.get(kanal)), "")

   def stufe_pause(self, kanal):
      """DE: Mac-App 0.9.3.1: zuletzt gelesene Ladestufe ist „Pause/Warten“ (zustand.pause_von, Zahlcode 4 in Kachel
      und Schnittstelle). Liest nichts vom Gerät. / EN: 0.9.3.1: last stage read is "pause/wait" (code 4 on tile and
      interface). Reads nothing from the device."""
      return stufe_art(self._stufe.get(kanal)) == "pause"

   def vorgang_fertig(self, kanal, progr, akstatus):
      """DE: Mac-App 0.9.3.1: Ist der Vorgang trotz „aktiv“ sicher zu Ende? Maßgeblich ist die zuletzt gelesene
      Ladestufe (kein neuer Gerätezugriff): „Erhaltungsladung“ folgt erst auf den letzten Ladeschritt (zwischen den
      Schritten steht das Gerät in „Pause/Warten“) → fertig, gleich welches Programm. „Entladen beendet“ nur beim
      reinen Entladen; bei mehrstufigen Programmen könnte es ein Zwischenstand sein → nicht fertig.
      EN: 0.9.3.1: has the run surely ended although "active"? Decisive is the last stage read (no new device
      access): "trickle charge" only follows the last charge step (between steps the device is in "pause/wait") →
      finished, whatever the program. "Discharge ended" only for plain discharge; for multi-step programs it could
      be an intermediate state → not finished."""
      art = stufe_art(self._stufe.get(kanal))
      if art == "erhaltung":
         return akstatus == AKSTAT_AKKU_VOLL
      if art == "entl_ende":
         return akstatus == AKSTAT_AKKU_LEER and progr == PROG_ENTLADEN
      return False

   # ------------------------------------------------------------------ Lesen (ALC-7000-Begriffe) / reading
   def read_Progr(self, kanal):
      """Programm des Kanals als ALC-7000-Programmcode der App. / channel program as the app's ALC 7000 program code."""
      p = self._params(kanal, frisch=True)
      pr = self.b.prog_nach_code(p.prog)
      return treiberdatei.PROGRAMM_APP.get(pr["app"], PROG_UNKNOWN) if pr else PROG_UNKNOWN

   def read_AnzZellen(self, kanal):
      return self._params(kanal).zellen

   def read_ILad(self, kanal):
      return self._params(kanal).ilad / 10000.0

   def read_IEntl(self, kanal):
      return self._params(kanal).ientl / 10000.0

   def read_CNenn(self, kanal):
      return self._params(kanal).kap / 1.0e7

   def read_AKTyp(self, kanal):
      t = self.b.typ_nach_code(self._params(kanal).typ)
      return treiberdatei.AKKUTYP_APP.get(t["app"], AKKU_TYP_NICD_NIMH) if t else AKKU_TYP_NICD_NIMH

   def read_KanStatus(self, kanal):
      art = stufe_art(self._stufe_lesen(kanal))
      return KSTAT_INAKTIV if art in ("leerlauf", "notaus") else KSTAT_AKTIV

   def read_AkStatus(self, kanal):
      """Akkuzustand aus der zuletzt gelesenen Ladestufe; im Leerlauf zählt ab 0,1 V ein Akku als angeschlossen.
      Battery state from the last stage read; when idle a battery counts as connected from 0.1 V."""
      art = stufe_art(self._stufe.get(kanal))
      if art == "erhaltung":
         return AKSTAT_AKKU_VOLL
      if art == "entl_ende":
         return AKSTAT_AKKU_LEER
      if art == "notaus":
         return AKSTAT_FEHLER
      if art == "leerlauf":
         return AKSTAT_AKKU_ANG if self._u.get(kanal, 0.0) >= 0.1 else AKSTAT_KEIN_AKKU
      return AKSTAT_AKKU_ANG

   def read_IRichtg(self, kanal):
      return self._richtung.get(kanal, STRR_UNDEF)

   def read_Mess(self, kanal):
      """Wie ALC 7000: [U in mV, I in mA, C in 10 mAh]. / As ALC 7000: [U mV, I mA, C in 10 mAh]."""
      d = self.anfrage(bytes([ord("m"), self._k(kanal)]))
      if len(d) in (24, 32):
         # Tabelle aller Kanäle (ältere Firmware) / table of all channels (older firmware)
         # Mac-App 0.8.8 (G36): Platz in der Tabelle = aufgedruckte Nummer − 1, auch bei Index 1–3 (ALC 8000)
         # 0.8.8 (G36): position in the table = printed number − 1, also with index 1–3
         i = 8 * (kanal - 1); w = d[i:i + 8]
      else:
         w = d[1:9]
      if len(w) < 4:
         raise Rs232Error(_T.t("vm093j.fe_085", "de"))
      u = u16(w, 0); i_ = u16(w, 2); c = u32(w, 4) if len(w) >= 8 else 0
      u = 0 if u == 0xFFFF else u
      i_ = 0 if i_ == 0xFFFF else i_
      c = 0 if c == 0xFFFFFFFF else c
      self._u[kanal] = u / 1000.0
      return [u, i_ / 10.0, c / 1.0e5]

   def temperaturen(self, frisch=False):
      """dict(akku, trafo, kuehler) in °C oder None, höchstens alle 30 s gelesen.
      dict(battery, transformer, heatsink) in °C or None, read at most every 30 s."""
      t, wert = self._tempcache
      if not frisch and time.monotonic() - t < 30:
         return wert
      try:
         d = self.anfrage(b"t", versuche=1)
         wert = dict(akku=temperatur(u16(d, 0)), trafo=temperatur(u16(d, 2)), kuehler=temperatur(u16(d, 4))) if len(d) >= 6 else None
      except Rs232Error:
         wert = None
      self._tempcache = (time.monotonic(), wert)
      return wert

   # ------------------------------------------------------------------ Schreiben / writing
   def _vormerken(self, kanal, feld, wert):
      self._neu_p.setdefault(kanal, {})[feld] = wert

   def write_AKTyp(self, kanal, typ, chemie=""):
      """Akkutyp vormerken; prüft, ob Gerät und Firmware ihn kennen. / pend the battery type; checks device and firmware."""
      g = self.b.typ_nach_app(typ, chemie)
      if g is None:
         raise Rs232Error(_T.t("vm093j.fe_014", "de") % (dict_akku_typ.get(typ, typ), self.b.name))
      ab = self.b.typ_nach_code(g).get("ab_firmware")
      if not self.fw_mindestens(ab):
         raise Rs232Error(_T.t("vm093j.fe_013", "de") % (dict_akku_typ.get(typ, typ), ab, self.version))
      self._vormerken(kanal, "typ", g)

   def write_AnzZellen(self, kanal, n):
      self._vormerken(kanal, "zellen", int(n))

   def write_CNenn(self, kanal, ah):
      self._vormerken(kanal, "kap", round(ah * 1.0e7))

   def write_ILad(self, kanal, a):
      self._vormerken(kanal, "ilad", round(a * 10000))

   def write_IEntl(self, kanal, a):
      self._vormerken(kanal, "ientl", round(a * 10000))

   def write_Zusatz(self, kanal, iform=None, pause=None, vollfaktor=None, aktivator=None, fuehler=None):
      """Zusätzliche Kanalparameter der ALC-8xxx-Familie vormerken (Formierstrom A, Pause s,
      Vollfaktor %/250, Bleiakku-Aktivator). / Pend additional channel parameters."""
      if iform is not None:
         self._vormerken(kanal, "iform", round(iform * 10000))
      if pause is not None:
         self._vormerken(kanal, "pause", int(pause) // 60 * 60)
      if vollfaktor is not None:
         self._vormerken(kanal, "vollfaktor", int(vollfaktor))
      if aktivator is not None or fuehler is not None:
         alt = self._neu_p.get(kanal, {}).get("flags", 0) or 0
         if aktivator is not None:
            alt = (alt & ~1) | (1 if aktivator else 0)
         if fuehler is not None:
            alt = (alt & ~2) | (2 if fuehler else 0)       # Bit 1: Temperaturfühler (CP-Auswertung 2.13)
         self._vormerken(kanal, "flags", alt)

   def _leerlauf_herstellen(self, kanal):
      """Sicherheitsprüfung vor P: Kanal muß im Leerlauf sein; fertige Vorgänge werden beendet, laufende nicht.
      Safety check before P: channel must be idle; finished runs are ended, running ones are not touched."""
      art = stufe_art(self._stufe_lesen(kanal))
      if art == "leerlauf":
         return
      if art in ("erhaltung", "entl_ende", "notaus"):
         self._befehl_A(kanal, stopp=True)
         art = stufe_art(self._stufe_lesen(kanal))
         if art == "leerlauf":
            return
      raise Rs232Error(_T.t("vm093j.fe_055", "de") % (kanal, STUFE_TEXT.get(art, art)))

   def write_Progr(self, kanal, programm):
      """Alle vorgemerkten Werte samt Programm mit einem P-Befehl übertragen ([A] 18.1).
      Send all pending values plus program in one P command."""
      pr = self.b.prog_nach_app(programm)
      if pr is None:
         raise Rs232Error(_T.t("c_treiber_alm.programm_nicht", "de"))
      self._leerlauf_herstellen(kanal)
      alt = self._params(kanal, frisch=True)
      neu = KanalParameter(**{f: getattr(alt, f) for f in KanalParameter.FELDER})
      neu.flags = 0                                # ohne Angabe kein Aktivator / no activator unless asked
      for f, w in self._neu_p.pop(kanal, {}).items():
         setattr(neu, f, w)
      neu.kanal = self._k(kanal)
      neu.prog = int(pr["code"])
      # kein Datenbankplatz / no database slot ([A] Tabelle 4)
      neu.akkunr = int(self.b.daten.get("kanaele", {}).get("kein_platz", 0x28)) + self._k(kanal)
      if neu.typ == 0xFF or self.b.typ_nach_code(neu.typ) is None:
         neu.typ = self.b.typ_nach_app(AKKU_TYP_NIMH) or 1
      t = self.b.typ_nach_code(neu.typ)
      erlaubt = t.get("programme_vor_2_08") if (t.get("programme_vor_2_08") and not self.fw_mindestens("2.08")) else t.get("programme")
      if erlaubt and pr["app"] not in erlaubt:
         raise Rs232Error(_T.t("c_treiber_alm.programm_nicht_erlaubt", "de") % (pr["name"], typ_name(neu.typ, self.b)))
      vfmax = int(t.get("vollfaktor_max", 150))
      if neu.vollfaktor not in (None, 250) and neu.vollfaktor > vfmax:
         self._vf_korr = _T.t("c_treiber_alc8xxx.vollfaktor", "de") % (neu.vollfaktor, vfmax, t["name"])
         neu.vollfaktor = vfmax
      else:
         self._vf_korr = ""
      kd = self.b.daten.get("kanaele", {})
      # Mac-App 0.8.7 (G11): Aktivator nur bei Blei, nicht bei AGM (Anleitung/Protokoll: nur Pb; „App: auch AGM“
      # ist unbelegt) – vorsichtigere Variante bis zum Gerätetest / 0.8.7 (G11): activator for lead only, not AGM
      akt_korr = ""
      if (neu.flags or 0) & 1 and (kanal not in self.b.aktivator_kanaele or t["app"] != "blei" or pr["app"] == "entladen"):
         if t["app"] == "agm" and kanal in self.b.aktivator_kanaele and pr["app"] != "entladen":
            akt_korr = _T.t("c_treiber_alc8xxx.aktivator_agm", "de")
         neu.flags &= ~1
      if (neu.flags or 0) & 2 and (kanal not in [int(x) for x in kd.get("fuehler", [])] or t["app"] not in ("nicd", "nimh", "lifepo4")):
         neu.flags &= ~2
      # Mac-App 0.8.8 (G10): Bit 1 (Temperaturfühler, nur K1) nur, wenn der Fühler wirklich mißt (Akkutemperatur
      # nicht ABE0h); sonst nicht setzen. / bit 1 only when the sensor really measures (not ABE0h).
      if (neu.flags or 0) & 2:
         try:
            ta = (self.temperaturen(frisch=True) or {}).get("akku")
         except Rs232Error:
            ta = None
         if ta is None:
            neu.flags &= ~2
            akt_korr = (akt_korr + ", " if akt_korr else "") + _T.t("c_treiber_alc8xxx.fuehler_misst_nicht", "de")
      if not neu.iform:
         # Formierstrom: 0,1 C, höchstens der Ladestrom / forming current: 0.1 C, at most the charge current
         neu.iform = max(100, min(neu.ilad or 100, round(neu.kap / 1.0e7 * 0.1 * 10000)))
      d = self.anfrage(b"P" + neu.als_befehl(self.neu, self.b), erwartet="p", frist=5.0)
      ist = KanalParameter.aus_antwort(d, self.b)
      self._p[kanal] = ist
      korr = []
      for f, name, fakt, einh in (("zellen", _T.t("c_treiber_alc8xxx.korr_zellen", "de"), 1, ""), ("ilad", _T.t("c_treiber.ladestrom", "de"), 10000.0, " A"),
                                  ("ientl", _T.t("c_treiber.entladestrom", "de"), 10000.0, " A"),
                                  ("kap", _T.t("c_treiber_alc8xxx.korr_kapazitaet", "de"), 1.0e7, " Ah"),
                                  ("iform", _T.t("c_treiber_alc8xxx.korr_formierstrom", "de"), 10000.0, " A"),
                                  ("typ", _T.t("begriffe.akkutyp", "de"), 1, ""), ("prog", _T.t("detail.v_programm", "de"), 1, "")):
         if getattr(ist, f) != getattr(neu, f):
            korr.append("%s %s → %s%s" % (name, _z(getattr(neu, f) / fakt), _z(getattr(ist, f) / fakt), einh))
      if getattr(self, "_vf_korr", ""):
         korr.insert(0, self._vf_korr)
      if akt_korr:
         korr.append(akt_korr)
      self._korrektur[kanal] = (_T.t("c_treiber_alc8xxx.korrigiert", "de") % ", ".join(korr)) if korr else ""
      if ist.zellen == 0 and neu.zellen:
         raise Rs232Error(_T.t("vm093j.fe_030", "de") % neu.zellen)

   def kanal_wiederherstellen(self, kanal, werte):
      """Kanalparameter aus einer Gerätesicherung schreiben – nur im Leerlauf, startet nichts.
      Write channel parameters from a device backup – only when idle, starts nothing."""
      art = stufe_art(self._stufe_lesen(kanal))
      if art != "leerlauf":
         raise Rs232Error(_T.t("vm093j.fe_054", "de") % (kanal, STUFE_TEXT.get(art, art)))
      p = KanalParameter(**{f: werte.get(f) for f in KanalParameter.FELDER})
      p.kanal = self._k(kanal)
      d = self.anfrage(b"P" + p.als_befehl(self.neu, self.b), erwartet="p", frist=5.0)
      self._p[kanal] = KanalParameter.aus_antwort(d, self.b)

   def korrektur_text(self, kanal):
      return self._korrektur.pop(kanal, "")

   def _befehl_A(self, kanal, stopp):
      """A-Befehl: Kanal starten oder beenden (01h); liefert die neue Ladestufe.
      A command: start or stop (01h) the channel; returns the new charge stage."""
      if stopp:
         code = 0x01
      elif self.b.schnittstelle.get("startcodes") or self.variante in ("g", "j"):
         # ALC 3000 PC / 5000 Mobile: Startcode je Programm ([C] Tabelle 1, <Befehl>)
         pr = self.b.prog_nach_code(self._params(kanal).prog or 1)
         code = int(pr.get("start", 0)) if pr else 0
      else:
         code = 0x00                               # [A] Tabelle 4: 00h = Funktion wird gestartet
      d = self.anfrage(bytes([ord("A"), self._k(kanal), code]), erwartet="a", frist=self.START_S)
      s = d[1] if len(d) >= 2 else (d[0] if d else 0)
      self._stufe[kanal] = s
      return s

   def write_KanAktivieren(self, kanal, aktion):
      """Kanal starten (vorgemerkte Werte vorher übertragen) oder stoppen. / start the channel (send pending values first) or stop it."""
      if aktion:
         if self._neu_p.get(kanal):
            # vorgemerkte Werte zuerst übertragen / send pending values first
            pr = self.b.prog_nach_code(self._params(kanal, frisch=True).prog)
            self.write_Progr(kanal, treiberdatei.PROGRAMM_APP.get(pr["app"], PROG_LADEN) if pr else PROG_LADEN)
         self._befehl_A(kanal, stopp=False)
      else:
         self._befehl_A(kanal, stopp=True)

   # ------------------------------------------------------------------ Akku-Datenbank im Gerät / device database
   def db_lesen(self, platz):
      return DatenbankEintrag.aus_antwort(self.anfrage(bytes([ord("d"), platz])), self.neu, self.b)

   def db_schreiben(self, eintrag):
      d = self.anfrage(b"D" + eintrag.als_befehl(self.neu, self.b), erwartet="d", frist=5.0)
      return DatenbankEintrag.aus_antwort(d, self.neu, self.b)

   # ------------------------------------------------------------------ Geräteparameter / device parameters
   def firmware(self):
      """Firmware-Fassung als Zahlentupel, z. B. (2, 8); () wenn unbekannt. / firmware as tuple."""
      import re
      m = re.search(r"(\d+)\.(\d+)", self.version or "")
      return (int(m.group(1)), int(m.group(2))) if m else ()

   def fw_mindestens(self, fassung):
      """True, wenn die Firmware mindestens „fassung“ ist (unbekannt: True). / True if the firmware is at least "fassung"."""
      if not fassung:
         return True
      ist = self.firmware()
      if not ist:
         return True
      a, b = (int(x) for x in str(fassung).split("."))
      return ist >= (a, b)

   def parameter_gruppen(self):
      """Parametergruppen, die dieses Gerät (mit dieser Firmware) kennt: [(art, titel, Satz)].
      parameter groups this device (with this firmware) knows."""
      erg = []
      for art, g in self.b.parameter.items():
         if g.get("nur_fw2") and not self.neu:
            continue
         if g.get("nur_kennung") and self.variante and self.variante not in g["nur_kennung"]:
            continue
         if not self.fw_mindestens(g.get("ab_firmware")):
            continue
         erg.append((art, g.get("titel", art), self.b.parameter_saetze[art]))
      return erg

   def parameter_lesen(self, art):
      """Liest eine Parametergruppe, art z. B. 'g' | 'h' | 'j' | 'e' | 'z' -> dict roher Werte.
      Reads a parameter group -> dict of raw values."""
      g = self.b.parameter.get(art)
      if g is None:
         raise Rs232Error(_T.t("vm093j.fe_093", "de") % (art, self.b.name))
      if g.get("nur_fw2") and not self.neu:
         raise Rs232Error(_T.t("vm093j.fe_036", "de"))
      return self.b.parameter_saetze[art].lesen(self.anfrage(g["lesen"].encode(), erwartet=g.get("antwort", g["lesen"])))

   def freigeschaltet(self, art):
      """Mac-App 3.2: am Gerät bestätigte Felder einer gesperrten Gruppe (je Seriennummer), sonst [].
      fields of a locked group confirmed at this device (per serial number), else []."""
      g = self.b.parameter.get(art) or {}
      if not g.get("nur_lesen") or not g.get("freischaltung"):
         return []
      from . import freischaltung
      return freischaltung.felder(self.b.schluessel, self.seriennummer, g["freischaltung"],
                                 freischaltung.kennung(self.b, art))

   def parameter_schreiben(self, art, werte):
      """Schreibt eine Parametergruppe nach Freischaltungs- und Querprüfung; liefert die Antwort des Geräts.
      Writes a parameter group after unlock and cross checks; returns the device's reply."""
      g = self.b.parameter.get(art)
      if g is None or not g.get("schreiben"):
         raise Rs232Error(_T.t("vm093j.fe_091", "de") % art)
      satz = self.b.parameter_saetze[art]
      jetzt = None
      if g.get("nur_lesen"):
         # Mac-App 3.2: nur nach Freischaltung, nur bestätigte Felder, nur innerhalb der Grenzen
         # only after unlock, only confirmed fields, only within limits
         frei = self.freigeschaltet(art)
         if not frei:
            raise Rs232Error(_T.t("vm093j.fe_092", "de") % art)
         jetzt = self.parameter_lesen(art)
         for f in satz.felder:
            if f.name in werte and werte[f.name] != jetzt.get(f.name):
               if f.name not in frei:
                  raise Rs232Error(_T.t("vm093j.fe_001", "de") % f.titel)
               t = f.pruefen(f.anzeige(werte[f.name]))
               if t:
                  raise Rs232Error(t)
         werte = dict(jetzt, **{k: v for k, v in werte.items() if k in frei})
      # Mac-App 0.9.4: Felder mit schreibbar_wenn_roh (LowBat-Grenze ALC 3000/5000) – maßgeblich ist der JETZT vom
      # Gerät gelesene Rohwert, nicht der des Aufrufers (Dialog, Gerätesicherung, Treibertest). Liegt er außerhalb des
      # Bereichs, wird er unverändert zurückgeschrieben; liegt er darin, muß auch der neue Wert darin liegen. Ohne
      # Lesen wird nicht geschrieben (parameter_lesen wirft dann).
      # 0.9.4: fields with schreibbar_wenn_roh – what counts is the raw value read from the device NOW, not the
      # caller's. Outside the range it is written back unchanged; inside, the new value must be inside too. No
      # read, no write (parameter_lesen raises).
      sperre = [f for f in satz.felder if f.schreibbar_wenn_roh is not None and (self.neu or not f.nur_neu)]
      if sperre:
         if jetzt is None:
            jetzt = self.parameter_lesen(art)
         werte = dict(werte)
         for f in sperre:
            ist = jetzt.get(f.name)
            if ist is None:
               raise Rs232Error(_T.t("c_rohsperre.fe_ungelesen", "de") % f.titel)
            if not f.roh_freigegeben(ist):
               werte[f.name] = ist
               continue
            neu = werte.get(f.name)
            if neu is None:
               werte[f.name] = ist
            elif not f.roh_freigegeben(neu):
               raise Rs232Error(_T.t("c_rohsperre.fe_bereich", "de") % (f.titel, neu, f.schreibbar_wenn_roh[0],
                                                                       f.schreibbar_wenn_roh[1]))
      # Mac-App 0.8.8 (L2/L3): Querprüfung über alle Gruppen – Entladeschluß < Erhaltung ≤ Ladespannung, Lager ≤
      # Erhaltung des Typs. Fehlende Gruppen werden (nur lesend) dazugeholt. / cross-check over all groups.
      alle = {}
      for a2, g2 in self.b.parameter.items():
         if a2 == art or (g2.get("nur_fw2") and not self.neu) or not self.fw_mindestens(g2.get("ab_firmware")):
            continue
         try:
            alle.update(self.parameter_lesen(a2))
         except Rs232Error:
            pass
      alle.update(werte)
      q = querpruefung(alle)
      if q:
         raise Rs232Error(_T.t("vm093j.fe_209", "de") % "; ".join(q))
      d = self.anfrage(g["schreiben"].encode() + satz.schreiben(werte), erwartet=g.get("antwort", g["lesen"]), frist=5.0)
      return satz.lesen(d)

   # ------------------------------------------------------------------ Datenlogger / data logger
   def logger_loeschen(self, kanal):
      if not self.neu:
         raise Rs232Error(_T.t("vm093j.fe_083", "de"))
      # Antwort „l“ + Kanal (Mac-App 0.8.8: so im Mitschnitt FW 2.08 und Thread 485982) / reply "l" + channel
      self.anfrage(bytes([ord("L"), self._k(kanal)]), erwartet="l", frist=5.0)

   def logger_index(self, kanal):
      """i-Befehl (nur FW ≥ 2): (letzter Startpunkt, [11 Ringeinträge]) als Satzpositionen 0–64999,
      FFFFh = leer (ChargeProfessional DataloggerConverter).
      i command (FW ≥ 2 only): (last start point, [11 ring entries]), FFFFh = empty."""
      d = self.anfrage(bytes([ord("i"), self._k(kanal)]))
      if len(d) < 3:
         raise Rs232Error(_T.t("vm093j.fe_053", "de"))
      return u16(d, 1), [u16(d, 3 + 2 * j) for j in range(11) if 3 + 2 * j + 1 < len(d)]

   def logger_kopf(self, kanal, start):
      """b-Befehl: Kopfdaten eines Vorgangs (Akkunr, Programm, Datum/Uhrzeit BCD, Typ, Zellen,
      Kapazität, Ströme, Pause) als dict. / b command: header data of a run as a dict."""
      d = self.anfrage(bytes([ord("b"), self._k(kanal)]) + p16(start), frist=3.0)
      if len(d) < 27:
         raise Rs232Error(_T.t("vm093j.fe_076", "de") % len(d))
      bcd = lambda x: 10 * (x >> 4) + (x & 0x0F)
      try:
         import datetime as _dt
         zeit = _dt.datetime(2000 + bcd(d[10]), bcd(d[9]), bcd(d[8]), bcd(d[7]), bcd(d[6]), bcd(d[5]))
      except ValueError:
         zeit = None
      # Mac-App 3.6: Datum/Uhrzeit sind nur beim ALC 5000 Mobile gültig (einziges Gerät mit Echtzeituhr,
      # ELVjournal 3/2009); sonst schätzt die App den Start aus der Dauer. Bytes 19/20 (3. Kopfsatz) wiederholen
      # Akkutyp und Zellenzahl ([A] 18.6, ELVjournal 3/2009 – bisher „unbekannt“).
      # date/time only valid on the ALC 5000 Mobile (only device with an RTC); bytes 19/20 repeat type and cells.
      if not self.b.kann("echtzeituhr"):
         zeit = None
      return dict(start=start, akkunr=d[3], prog=d[4], zeit=zeit, typ=d[11], zellen=d[12], kap=u32(d, 13),
                  ilad=u16(d, 17), typ2=d[19], zellen2=d[20], ientl=u16(d, 21), iform=u16(d, 23), pause=u16(d, 25))

   # ------------------------------------------------------------------ Zusatzbefehle / extra commands
   # Mac-App 3.6, ELVjournal 3/2009 („ChargeEasy Teil 2“): c/C Echtzeituhr (nur ALC 5000 Mobile, 6 × BCD:
   # Sekunde, Minute, Stunde, Tag, Monat, Jahr), n/N aktiver Akku und K Transponder (nur ALC 3000 PC).
   # Lesen ist frei; Schreiben (C, N, K) nur mit Fähigkeit in der Treiberdatei und über die Schreibsperre.
   # c/C real-time clock (5000 only), n/N active battery and K transponder (3000 only); writing gated.
   def uhr_lesen(self):
      """c-Befehl: Uhrzeit des ALC 5000 Mobile als datetime. / c command: clock of the ALC 5000 Mobile."""
      if not self.b.kann("echtzeituhr"):
         raise Rs232Error(_T.t("vm093j.fe_027", "de") % self.b.name)
      d = self.anfrage(b"c", erwartet="c")
      if len(d) < 6:
         raise Rs232Error(_T.t("vm093j.fe_107", "de"))
      bcd = lambda x: 10 * (x >> 4) + (x & 0x0F)
      import datetime as _dt
      return _dt.datetime(2000 + bcd(d[5]), bcd(d[4]), bcd(d[3]), bcd(d[2]), bcd(d[1]), bcd(d[0]))

   def uhr_stellen(self, zeit):
      """C-Befehl: stellt die Uhr (6 × BCD, nur ALC 5000 Mobile). / C command: sets the clock (ALC 5000 Mobile only)."""
      if not self.b.kann("echtzeituhr"):
         raise Rs232Error(_T.t("vm093j.fe_027", "de") % self.b.name)
      bcd = lambda x: ((x // 10) << 4) | (x % 10)
      roh = bytes(bcd(x) for x in (zeit.second, zeit.minute, zeit.hour, zeit.day, zeit.month, zeit.year % 100))
      self.anfrage(b"C" + roh, erwartet="c", frist=3.0)

   def aktiver_akku_lesen(self):
      """n-Befehl (ALC 3000 PC): Datenbankplatz des aktiven Akkus. / n command: active battery slot."""
      if not self.b.kann("transponder"):
         raise Rs232Error(_T.t("vm093j.fe_035", "de"))
      d = self.anfrage(b"n", erwartet="n")
      if len(d) < 1:
         raise Rs232Error(_T.t("vm093j.fe_019", "de"))
      return d[0]

   def aktiven_akku_setzen(self, platz):
      """N-Befehl (ALC 3000 PC): setzt den aktiven Akku. / N command: sets the active battery."""
      if not self.b.kann("transponder"):
         raise Rs232Error(_T.t("vm093j.fe_035", "de"))
      self.anfrage(bytes([ord("N"), int(platz)]), erwartet="n")

   def transponder(self, platz, anlernen=True):
      """K-Befehl (ALC 3000 PC): Transponder für einen Datenbankplatz anlernen (1) oder löschen (0).
      Die Antwort ist nicht beschrieben – die App wartet auf irgendeine Antwort.
      K command: learn (1) or delete (0) the transponder of a slot; reply not documented."""
      if not self.b.kann("transponder"):
         raise Rs232Error(_T.t("vm093j.fe_101", "de"))
      self.anfrage(bytes([ord("K"), int(platz), 1 if anlernen else 0]), frist=5.0, versuche=1)

   def logger_vorgaenge(self, kanal):
      """Bis zu 10 gespeicherte Vorgänge, neuester zuerst: Liste dict(start, ende, anzahl, kopf).
      FW < 2: nur der letzte Vorgang. / up to 10 stored runs, newest first."""
      p = self._params(kanal, frisch=True)
      ende = p.messende or 0
      if not self.neu:
         return [dict(start=0, ende=ende, anzahl=ende, kopf=None)]
      letzter, ring = self.logger_index(kanal)
      if letzter == 0xFFFF or letzter not in ring:
         return []
      pos = ring.index(letzter)
      erg = []
      for n in range(len(ring)):
         st = ring[(pos - n) % len(ring)]
         if st == 0xFFFF or len(erg) >= 10:
            break
         anzahl = (ende - (st + 3)) % 65000
         kopf = None
         try:
            kopf = self.logger_kopf(kanal, st)
         except Rs232Error:
            pass
         erg.append(dict(start=st, ende=ende, anzahl=anzahl, kopf=kopf))
         ende = st                # der ältere endet vor dem Start des jüngeren / older ends before the newer starts
      return erg

   def logger_block(self, kanal, block):
      """Block mit 100 Datensätzen zu je 8 Byte (U 2, I 2, C 4; [A] 18.6, [C]).
      Block of 100 records of 8 bytes each (U 2, I 2, C 4)."""
      d = self.anfrage(bytes([ord("v"), self._k(kanal)]) + p16(block), frist=6.0)
      roh = d[3:] if len(d) >= 3 else b""
      saetze = []
      for i in range(0, min(len(roh), 800) - 7, 8):
         w = roh[i:i + 8]
         saetze.append((u16(w, 0), u16(w, 2), u32(w, 4), bytes(w)))
      return saetze

   @staticmethod
   def _ist_kopfsatz(w):
      # Kopfsatz 1: Akkunr, Prog, sek, min, std, tag, mon, jahr ([A] 18.6) – Plausibilitätsprüfung,
      # denn laut Dashboard-Beobachtung fehlen die Kopfsätze bei FW 2.08 oft.
      # header record 1 plausibility check (headers are often missing with FW 2.08)
      bcd = lambda x: (x >> 4) <= 9 and (x & 0x0F) <= 9
      wert = lambda x: 10 * (x >> 4) + (x & 0x0F)
      return (w[0] <= 0x2B and w[1] <= 8 and all(bcd(x) for x in w[2:8]) and wert(w[2]) < 60 and wert(w[3]) < 60
              and wert(w[4]) < 24 and 1 <= wert(w[6]) <= 12)

   def logger_lesen(self, kanal, fortschritt=None, vorgang=None, mit_kapazitaet=False):
      """Den letzten Vorgang des Kanals aus dem Datenlogger lesen. Liefert Liste (sek, U V, I A),
      Raster 5 s. FW ≥ 2: Ringspeicher vom letzten Startpunkt (i) bis Messende (p);
      FW < 2: p liefert die Anzahl der Meßwerte.
      Read the channel's last run from the data logger. Returns list (sec, U V, I A), 5 s grid."""
      if vorgang is not None:
         # Mac-App 3.1: gewählter Vorgang; Meßdaten ab Start + 3 (davor 3 Kopfsätze, CP)
         start, anzahl = ((vorgang["start"] + 3) % 65000, vorgang["anzahl"]) if self.neu else (0, vorgang["anzahl"])
      else:
         p = self._params(kanal, frisch=True)
         ende = p.messende or 0
         if self.neu:
            try:
               start, _ = self.logger_index(kanal)
               start = (start + 3) % 65000
            except Rs232Error:
               start = 0
            anzahl = (ende - start) % 65000 if ende != start else 0
         else:
            start, anzahl = 0, ende
      bloecke = []
      b = start // 100
      for _ in range(min(650, (start % 100 + anzahl + 99) // 100)):
         bloecke.append(b); b = (b + 1) % 650
      roh = []
      for j, b in enumerate(bloecke):
         try:
            saetze = self.logger_block(kanal, b)
         except Rs232Error:
            self._params(kanal, frisch=True)     # nach NAK einmal p, dann neu versuchen (Dashboard-Hinweis)
            saetze = self.logger_block(kanal, b)
         roh.extend(saetze)
         if fortschritt:
            fortschritt(j + 1, len(bloecke))
      roh = roh[start % 100:start % 100 + anzahl] if anzahl else []
      erg = []
      for j, (u, i_, c, _) in enumerate(roh):
         if u == 0xFFFF and i_ == 0xFFFF:
            continue
         t = (5 * j, (0 if u == 0xFFFF else u) / 1000.0, (0 if i_ == 0xFFFF else i_) / 10000.0)
         if mit_kapazitaet:
            t += ((0 if c == 0xFFFFFFFF else c) / 10000.0,)      # mAh
         erg.append(t)
      return erg

   # ------------------------------------------------------------------ Grenzen / limits
   def kanalgrenze(self, k, unenn, laden=True):
      """Höchststrom des Kanals bei dieser Nennspannung (ohne Angabe 1 A). / maximum channel current at this voltage."""
      g = self.b.grenzen.get(k)
      if not g:
         return 1.0
      return treiberdatei.kanal_hoechststrom(g, unenn, laden)

   def entlade_c_max(self, t):
      """Mac-App 3.6: höchster Entladestrom in C für einen Akkutyp der Treiberdatei; vor Firmware 2.08 gilt
      entlade_c_max_vor_2_08 (LiPo 2 C). / maximum discharge C; before firmware 2.08 the _vor_2_08 value."""
      if t.get("entlade_c_max_vor_2_08") is not None and not self.fw_mindestens("2.08"):
         return float(t["entlade_c_max_vor_2_08"])
      return float(t.get("entlade_c_max", 2))

   def nachbar(self, k):
      return self.b.geteilt.get(k)

   def endstufen_paar(self, k):
      return self.b.endstufen.get(k)

   def start_pruefen(self, kanal):
      """Sicherheitsprüfung vor dem Start: Typ, Spannung, Zellen, C-Raten, Kapazität, Mindeststrom, Leistung.
      Liefert die Meldungen ("" = in Ordnung). / safety check before start; returns messages ("" = fine)."""
      m = ""
      if self.b.typ_nach_app(kanal.AKTyp) is None:
         m += _T.t("c_treiber_alm.typ_unbekannt", "de") % (self.b.name, dict_akku_typ.get(kanal.AKTyp, "?")) + "\n"
      umax = dict_akku_uzelle_max.get(kanal.AKTyp, 1.6)
      if kanal.AnzZellen and kanal.UMess > umax * kanal.AnzZellen:
         m += _T.t("vm093j.fe_011", "de") + "\n"
      code = self.b.typ_nach_app(kanal.AKTyp)
      t = self.b.typ_nach_code(code) if code is not None else None
      nr = getattr(kanal, "kanalnummer", 1)
      if t:
         zm = t.get("zellen_max")
         if zm and kanal.AnzZellen and kanal.AnzZellen > zm[min(nr, len(zm)) - 1]:
            m += _T.t("vm093j.fe_049", "de") % (zm[min(nr, len(zm)) - 1], t["name"], nr) + "\n"
         lc = float(t.get("lade_c_max", 2))
         if kanal.CNenn and kanal.ILad > kanal.CNenn * lc + 0.001:
            m += _T.t("c_treiber_alc8xxx.lade_c_max", "de") % (
               ("%g" % lc).replace(".", ","), t["name"]) + "\n"
         ec = self.entlade_c_max(t)
         if kanal.CNenn and kanal.IEntl > kanal.CNenn * ec + 0.001:
            m += _T.t("c_treiber_alc8xxx.entlade_c_max", "de") % (("%g" % ec).replace(".", ","), t["name"]) + "\n"
      elif kanal.CNenn and kanal.ILad > kanal.CNenn * 2:
         m += _T.t("vm093j.fe_081", "de") + "\n"
      # Mac-App 3.6: Kapazitätsbereich je Kanal (Anleitung) / capacity range per channel
      kap = self.b.daten.get("kanaele", {}).get("kapazitaet")
      if kap and kanal.CNenn:
         lo, hi = kap[min(nr, len(kap)) - 1]
         if not lo - 1e-9 <= kanal.CNenn <= hi + 1e-9:
            m += _T.t("c_treiber_alc8xxx.kapazitaet_kanal", "de") % (_z(float(lo)), _z(float(hi)), nr) + "\n"
      smin = self.b.daten.get("kanaele", {}).get("strom_min")
      if smin and kanal.ILad and kanal.ILad < smin[min(nr, len(smin)) - 1] - 1e-6:
         m += _T.t("c_treiber_alc8xxx.lade_min", "de") % ("%g" % smin[min(nr, len(smin)) - 1]).replace(".", ",") + "\n"
      m += leistung_pruefen(self.b, kanal, t)
      return m


# Mac-App 0.8.8 (L2/L3): Lagerspannungs-Felder (z) → Kürzel der Lade-/Erhaltefelder / storage fields → type suffix
LAGER_ZU_TYP = {"lager_li41": "liion", "lager_li42": "lipo", "lager_li435": "li435", "lager_nizn": "nizn"}
# Mac-App 0.9.3.1: Namen aus dem Katalog (str-Wert deutsch) / names from the catalogue (str value German)
QUER_NAMEN = {"nc": "NiCd", "nimh": "NiMH", "liion": _T.KText("c_treiber_alc8xxx.quer_liion"),
              "lipo": _T.KText("c_treiber_alc8xxx.quer_lipo"), "pb": _T.KText("chemie.blei"),
              "lifepo": "LiFePO4", "li435": "Li-4.35", "nizn": "NiZn", "agm": "AGM/CA"}


def querpruefung(w):
   """Mac-App 0.8.8 (L2/L3): Rohwerte (mV je Zelle) aller Parametergruppen querprüfen: Entladeschluß (ue_x) unter
   Erhaltespannung (uh_x), Erhaltespannung höchstens Ladespannung (ul_x), Lagerspannung (z) höchstens
   Erhaltespannung (ohne uh_x und bei NiZn: unter der Ladespannung). Liefert die Liste der Fehler (leer = in Ordnung).
   cross-check raw values (mV per cell): ue < uh ≤ ul, storage ≤ uh (or < ul); returns list of problems."""
   def v(n):
      x = w.get(n)
      return int(x) if isinstance(x, (int, float)) and x else None

   def z(x):
      return ("%.3f" % (x / 1000.0)).rstrip("0").rstrip(".").replace(".", ",")
   fehler = []
   for x in sorted({n.split("_", 1)[1] for n in w if n[:3] in ("ue_", "uh_", "ul_")}):
      ue, uh, ul = v("ue_" + x), v("uh_" + x), v("ul_" + x)
      name = QUER_NAMEN.get(x, x)
      if ue and uh and ue >= uh:
         fehler.append(_T.t("vm093j.fe_003", "de") % (name, z(ue), z(uh)))
      elif ue and ul and ue >= ul:
         fehler.append(_T.t("vm093j.fe_004", "de") % (name, z(ue), z(ul)))
      if uh and ul and uh > ul:
         fehler.append(_T.t("vm093j.fe_005", "de") % (name, z(uh), z(ul)))
   for f, x in LAGER_ZU_TYP.items():
      lg, uh, ul = v(f), v("uh_" + x), v("ul_" + x)
      name = QUER_NAMEN.get(x, x)
      # NiZn: Werkswert Lager 1,73 V liegt über der Erhaltung 1,65 V (Mitschnitt FW 2.08) → nur gegen die Ladespannung
      # NiZn: factory storage 1.73 V is above float 1.65 V (FW 2.08 capture) → only against the charge voltage
      if x == "nizn":
         uh = None
      if lg and uh and lg > uh:
         fehler.append(_T.t("vm093j.fe_007", "de") % (name, z(lg), z(uh)))
      elif lg and ul and lg >= ul:
         fehler.append(_T.t("vm093j.fe_006", "de") % (name, z(lg), z(ul)))
   return fehler


def leistung_pruefen(b, kanal, t=None):
   """Mac-App 3.8: gemeinsame Ladeleistung (kanaele.leistung_gemeinsam) in der Startprüfung. Gerechnet wird wie bei
   der Kanalgrenze mit der Nennspannung (Zellen × u_nenn) dieses Kanals plus der gemessenen Ladeleistung der
   gerade ladenden Nachbarn der Gruppe. Liefert eine Meldung oder "".
   shared charging power in the start check: nominal voltage × charge current of this channel plus the measured
   charging power of the charging neighbours in the group; returns a message or ""."""
   nr = getattr(kanal, "kanalnummer", 1)
   g = b.leistungsgruppe(nr) if hasattr(b, "leistungsgruppe") else None
   if not g or not getattr(kanal, "ILad", 0):
      return ""
   if t is None:
      code = b.typ_nach_app(kanal.AKTyp)
      t = b.typ_nach_code(code) if code is not None else None
   unenn = (float(t.get("u_nenn", 1200)) / 1000.0 * (kanal.AnzZellen or 1)) if t else float(getattr(kanal, "UNenn", 0) or 0)
   if unenn <= 0:
      return ""
   frei = float(g["va"])
   nachbarn = ""
   try:
      from . import restzeit
      lf = restzeit.leistung_frei(kanal)
      if lf:
         frei = lf[0]
         if frei < float(g["va"]) - 0.05:
            nachbarn = _T.t("c_treiber_alc8xxx.nachbarn", "de") % _z(round(frei, 1))
   except Exception:
      _plog.warning("leistung_pruefen: Nachbarkanäle werden dann nicht eingerechnet (Prüfung läuft mit", exc_info=True)
   bedarf = unenn * float(kanal.ILad)
   if bedarf > frei + 0.05:
      return (_T.t("c_treiber_alc8xxx.leistung", "de") % (
                 "+".join(str(x) for x in g["kanaele"]), _z(float(g["va"])), _z(round(unenn, 2)), _z(float(kanal.ILad)),
                 _z(round(bedarf, 1)), nachbarn, _z(round(max(frei, 0.0) / unenn, 3)))) + "\n"
   return ""


def _z(x):
   return ("%.3f" % x).rstrip("0").rstrip(".").replace(".", ",") if isinstance(x, float) else str(x)
