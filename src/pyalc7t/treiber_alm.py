# -*- coding: utf-8 -*-
# Mac-App 3.7: Treiber der Protokollfamilie „elv-alm“ – ELV Akku-Lade-Meßgeräte ALM 7004, 7006, 7010, 9010 M
# Mac app 3.7: driver of the protocol family "elv-alm" – ELV battery charge/measure units ALM 7004 … 9010 M
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Protokoll (Doku/Protokolle_PMess4Win_ALMWIN.md, Abschnitte 1, 2 und 4; nur die Schnittstellenfakten, aus
# zwei unabhängigen Programmen statisch ermittelt, kein fremder Code):
#   - 9600 Bd, 8 Datenbits, ungerade Parität, 1 Stopbit, DTR aus (Parität und DTR aus der Treiberdatei)
#   - Befehl: 01 (SOH) + Befehlsbuchstabe + Parameter als ASCII-Text + 04 (EOT)
#   - Antwort: Text + 03 (ETX); Bestätigung eines Schreibbefehls: 06 03; Steuerzeichen außer 03/06 überlesen
#   - keine Prüfsumme, keine Maskierung, Zeitlimit 1500 ms, immer nur ein offener Befehl
#   - Kanal wird mit „K n“ vorgewählt (Zustand im Gerät), nur ALM 7010/9010
#   - Meßwerte „w“: <Zustand>[:]<U mV>,<I mA>,<C 10 mAh>; beginnt U mit „:“ oder „@“, steht das für „1“ und
#     der Wert zählt zehnfach (Präfixregel, in beiden Programmen gleich)
# Protocol: 9600 8O1, DTR off; frame SOH + letter + ASCII parameters + EOT; reply text + ETX, ACK = 06 03;
# no checksum, no escaping; channel preselected with "K n"; measurement record "w" with the ':'/'@' prefix rule.
#
# Schreibbefehle (F, T, P, I, S, A, M) sendet der Treiber bei einem ungeprüften Treiber erst nach der Freigabe
# je Gerät; Lesen und Aufzeichnen gehen sofort. Es gibt keine Seriennummer – die Freigabe gilt je Treiber.
# Write commands only after the per-device unlock for unverified drivers; reading and recording work at once.
#
import time
import serial

from .alccore import *
from .alcrs232 import Rs232Error, _rohlog
from . import treiberdatei

SOH, EOT, ETX, ACK = 0x01, 0x04, 0x03, 0x06
SCHREIBBEFEHLE = "FTPISAM"           # Großbuchstaben, die etwas im Gerät ändern / letters that change the device


ZUSTAENDE_W = (" ", "L", "E")       # „ “ = Akku-Spannungsmessung (LogView) / battery voltage measurement


def messwert_lesen(text):
   """„w“-Antwort zerlegen: (Zustand, U in mV, I in mA, C in 10 mAh). Wirft ValueError bei allem, was nicht genau
   paßt. Mac-App 0.4.1: feste Breite wie bei LogView – Zustand („ “, „L“, „E“), dann U, „,“, I, „,“, C mit je genau
   5 Ziffern. Sätze mit Präfix „:“/„@“ (ALMWIN/PMess4Win-Regel für Packs über 10 bzw. 20 V) werden verworfen, solange
   ihre Deutung am Gerät nicht geklärt ist (Prüfpunkt „praefix-20v“) – lieber kein Meßwert als ein falscher.
   parse the "w" reply with fixed width (5 digits each); prefixed records are rejected until verified."""
   if not text:
      raise ValueError("leere Meßwertantwort")
   st = text[0]
   if st not in ZUSTAENDE_W:
      raise ValueError("Meßwertantwort mit unbekanntem Zustand: %r" % text)
   teile = text[1:].split(",")
   if any(t[:1] in (":", "@") for t in teile) or text[1:2] in (":", "@"):
      raise ValueError("Meßwertsatz mit Präfix verworfen (Deutung offen, Prüfpunkt praefix-20v): %r" % text)
   if len(teile) != 3 or not all(len(t) == 5 and t.isdigit() for t in teile):
      raise ValueError("Meßwertsatz nicht in fester Breite (3 × 5 Ziffern), verworfen: %r" % text)
   return st, int(teile[0]), int(teile[1]), int(teile[2])


def stufen(zellen, u_nenn_mv, stufe_v):
   """Nennspannungsstufen für den P-Befehl: Zellen × Nennspannung ÷ Stufe (1,2 V; Blei 2 V).
   nominal voltage steps for the P command."""
   return max(1, int(round(zellen * float(u_nenn_mv) / 1000.0 / float(stufe_v))))


class AlmTreiber(object):
   """ELV ALM 7004/7006/7010/9010 über RS-232. Bietet dieselbe Schnittstelle wie die anderen Treiber.
   ELV ALM via RS-232; same interface as the other drivers."""

   ANTWORT_S = 1.5
   TIMEOUT = 0.05

   def __init__(self, device, modell="alm7004", seriell=None, beschreibung=None):
      """Treiber für ein Gerät anlegen; Zeiten kommen aus der Treiberdatei, seriell ersetzt pyserial (Tests).
      EN: creates the driver for a device; timings come from the driver file, seriell replaces pyserial (tests)."""
      self.__device__ = device
      self.b = beschreibung or treiberdatei.beschreibung(modell)
      self.modell = self.b.schluessel
      sch = self.b.schnittstelle
      self.ANTWORT_S = float(sch.get("antwort_s", self.ANTWORT_S))
      # Mac-App 0.4.1: Mindestabstand zwischen zwei Abfragen derselben Größe (ALMWIN: 5 s bis 1 h, Vorgabe 30 s);
      # öfter liefert der Treiber die zuletzt gelesene Antwort. / minimum interval between two identical queries.
      self.ABFRAGE_MIN_S = float(sch.get("abfrage_min_s", 0.0))
      self._zuletzt = {}               # (kanal, befehl) → (Zeit, Antwort) / (channel, command) → (time, reply)
      self.PAUSE_SCHREIBEN_S = float(sch.get("pause_schreiben_s", 0.0))
      self._letzter_schreib = 0.0
      self._letzte_mess = {}           # letzter gültiger Meßwert je Kanal / last valid measurement per channel
      self.ser = seriell               # für Tests: fertiges Objekt mit read/write / for tests: ready object
      self._offen = seriell is not None
      self.kennung = ""
      self.version = ""
      self.seriennummer = ""           # die ALM melden keine Seriennummer / the ALM report no serial number
      self.variante = ""
      self._kanal = None               # vorgewählter Kanal / preselected channel
      self._stand = {}                 # zuletzt eingestellte Werte je Kanal / last set values per channel
      self._offen_werte = {}           # vorgemerkt, noch nicht gesendet / pending, not yet sent
      self._zustand = {}               # letztes Zustandszeichen aus „w“ / last state letter from "w"
      self._aktiv = {}
      self._u = {}
      self._korrektur = {}

   # ------------------------------------------------------------------ Verbindung / connection
   def isOpen(self):
      return self._offen

   def open(self):
      """Serielle Schnittstelle nach der Treiberdatei öffnen (Vorgabe 9600 8O1, DTR aus).
      EN: opens the serial port as the driver file says (default 9600 8O1, DTR off)."""
      sch = self.b.schnittstelle
      try:
         s = serial.Serial()
         s.port = self.__device__
         s.baudrate = int(sch.get("baud", 9600))
         s.bytesize = int(sch.get("datenbits", 8))
         s.parity = {"E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}.get(str(sch.get("paritaet", "O")), serial.PARITY_NONE)
         s.stopbits = int(sch.get("stopbits", 1))
         s.timeout = self.TIMEOUT
         s.write_timeout = 2                # Mac-App 0.9.3: Schreiben nie endlos / never write endlessly
         s.rtscts = False
         s.dsrdtr = False
         # DTR vor dem Öffnen setzen, damit die Leitung gar nicht erst anzieht (ALMWIN/PMess4Win: DTR aus)
         # set DTR before opening so the line is never raised
         s.dtr = bool(sch.get("dtr", False))
         s.open()
         from .alcrs232 import io_beobachten   # Mac-App 0.9.3: Lebenszeichen / sign of life
         self.ser = io_beobachten(s)
         self._offen = True
         time.sleep(0.2)
      except Exception:
         raise Rs232Error("Kann serielle Schnittstelle " + str(self.__device__) + " nicht öffnen")

   def close(self):
      """Schnittstelle schließen; gilt danach immer als geschlossen. / closes the port; it always counts as closed then."""
      try:
         if self.ser is not None:
            self.ser.close()
      except Exception:
         raise Rs232Error("Kann serielle Schnittstelle nicht schließen")
      finally:
         self._offen = False

   # ------------------------------------------------------------------ Rahmen / frames
   def _lesen_bis_etx(self, frist):
      """Byteweise bis ETX lesen, höchstens frist Sekunden; liefert (Text ohne Steuerzeichen, Rohbytes).
      EN: reads byte by byte up to ETX, at most frist seconds; returns (text without control chars, raw bytes)."""
      roh = bytearray(); text = bytearray()
      ende = time.monotonic() + frist
      while time.monotonic() < ende:
         c = self.ser.read(1)
         if not c:
            continue
         roh += c
         b = c[0]
         if b == ETX:
            return bytes(text), bytes(roh)
         if b < 0x20 and b != ACK:
            continue                   # Steuerzeichen überlesen (auch ein führendes 02) / skip control chars
         text.append(b)
      raise Rs232Error("Timeout beim Lesen von serieller Schnittstelle")

   def anfrage(self, befehl, parameter="", schreiben=False, frist=None, versuche=2):
      """Befehl senden. Lesen: Antworttext ohne ETX; Schreiben: True bei 06 03.
      send a command; read: reply text without ETX; write: True on 06 03."""
      if befehl[:1] not in ("w", "s", "k"):
         self._zuletzt.clear()
      if schreiben and self.PAUSE_SCHREIBEN_S > 0:
         # Mac-App 0.4.1: zwischen Einstellbefehlen mindestens 400 ms (LogView) / at least 400 ms between settings
         warte = self._letzter_schreib + self.PAUSE_SCHREIBEN_S - time.monotonic()
         if warte > 0:
            time.sleep(warte)        # nach jedem anderen Befehl wieder frisch lesen / re-read after any other command
      if schreiben and befehl[:1] in SCHREIBBEFEHLE and getattr(self.b, "ungeprueft", False):
         from . import sammlungen
         if not sammlungen.schreiben_freigegeben(self.b, self.seriennummer):
            raise Rs232Error(sammlungen.sperrtext(self.b, self.seriennummer))
      rahmen = bytes([SOH]) + (befehl + parameter).encode("ascii") + bytes([EOT])
      frist = frist or self.ANTWORT_S
      letzter = "keine Antwort"
      for versuch in range(versuche):
         t0 = time.monotonic()
         try:
            self.ser.reset_input_buffer()
         except Exception:
            pass
         try:
            self.ser.write(rahmen)
         except Exception:
            raise Rs232Error("Kann nicht auf serielle Schnittstelle schreiben")
         try:
            text, roh = self._lesen_bis_etx(frist)
         except Rs232Error as e:
            letzter = e.value; text, roh = None, b""
         _rohlog("%s [%s] %s -> %s  [tx %s | rx %s] %.2fs" % (
            time.strftime("%H:%M:%S"), self.modell, befehl + parameter, "-" if text is None else repr(text),
            rahmen.hex(" "), roh.hex(" "), time.monotonic() - t0))
         if text is not None:
            if schreiben:
               self._letzter_schreib = time.monotonic()
               if text[:1] == bytes([ACK]):
                  return True
               letzter = "keine Bestätigung (Antwort %r)" % text
            else:
               return text.decode("latin-1").rstrip(" ")
         time.sleep(0.1)
      raise Rs232Error("Befehl %s: %s" % (befehl, letzter))

   def _waehlen(self, kanal):
      """Kanal vorwählen (K), nur bei mehreren Kanälen. / preselect the channel (K), only with several."""
      if self.b.kanaele <= 1 or self.b.kanal_im_rahmen != "vorwahl":
         return
      if self._kanal != kanal:
         self.anfrage("K", str(int(kanal)), schreiben=True)
         self._kanal = kanal

   # ------------------------------------------------------------------ Kennung / identification
   def verbinden(self):
      """Gerät erkennen: „f“ muß einen gültigen Zustandsbuchstaben liefern, „v“ die Variante (Modell).
      EN: detects the device: "f" must return a valid state letter, "v" the variant (model)."""
      f = self.anfrage("f")
      erlaubt = self.b.erkennung.get("antworten_f", ["A", "E", "F", "L", "T", "W", "Z"])
      if f[:1] not in erlaubt:
         raise Rs232Error("An der Schnittstelle meldet sich kein ALM (Antwort auf „f“: %r)" % f)
      v = self.anfrage("v", frist=max(0.5, self.ANTWORT_S)).strip()
      var = self.b.variante(v[:1]) if v else None
      if not var:
         raise Rs232Error("Unbekannte ALM-Kennung „%s“" % v)
      self.variante = v[:1]
      self.kennung = var["name"]
      self.version = ""
      hinweis = ""
      soll = str(self.b.erkennung.get("variante", ""))
      if soll and soll != self.variante:
         hinweis = ("Eingestellt ist „%s“, das Gerät meldet sich aber als %s (Kennung %s). "
                    "Bitte in den Einstellungen das passende Modell wählen." % (self.b.name, var["name"], v))
      self._kanal = None
      return dict(kennung=var["name"], version="Kennung %s" % v, modell=var["name"], kanaele=self.b.kanaele,
                  hinweis=hinweis)

   def read_ident(self):
      return self.kennung or self.b.name

   def read_version(self):
      return self.version

   # ------------------------------------------------------------------ Lesen / reading
   def _st(self, kanal):
      return self._stand.setdefault(kanal, dict(typ=None, zellen=0, kap=0.0, ilad=0.0, ientl=0.0))

   def read_Progr(self, kanal):
      """Laufendes Programm des Kanals (Antwort auf „f“ als Programmcode). / the running program of the channel."""
      self._waehlen(kanal)
      f = self.anfrage("f")
      pr = self.b.prog_nach_code(ord(f[0])) if f else None
      return treiberdatei.PROGRAMM_APP.get(pr["app"], PROG_UNKNOWN) if pr else PROG_UNKNOWN

   def read_AnzZellen(self, kanal):
      return self._st(kanal)["zellen"]

   def read_ILad(self, kanal):
      return self._strom_lesen(kanal, laden=True)

   def read_IEntl(self, kanal):
      return self._strom_lesen(kanal, laden=False)

   def _strom_lesen(self, kanal, laden):
      """„i“ zurücklesen: S (super schnell), C<n> (Kapazität/n) oder manueller Strom in mA ab Zeichen 2.
      read back "i": S, C<n> or manual current in mA from character 2."""
      st = self._st(kanal)
      if self.b.strom.get("getrennt"):
         return st["ilad"] if laden else st["ientl"]
      try:
         self._waehlen(kanal)
         t = self.anfrage("i")
      except Rs232Error:
         return st["ilad"] if laden else st["ientl"]
      if t[:1] == "S":
         return st["ilad"] if laden else st["ientl"]
      if t[:1] == "C" and t[1:].strip().isdigit():
         # Mac-App 0.5.1: C/n ohne bekannte Nennkapazität ist kein mA-Wert / C/n without known capacity is not mA
         n = int(t[1:].strip())
         return st["kap"] / n if st["kap"] and n else (st["ilad"] if laden else st["ientl"])
      ziffern = t[1:].strip()
      if ziffern.isdigit():
         return int(ziffern) / 1000.0
      return st["ilad"] if laden else st["ientl"]

   def read_CNenn(self, kanal):
      return self._st(kanal)["kap"]

   def read_AKTyp(self, kanal):
      """Akkutyp des Kanals als App-Typ (Vorgabe NiCd/NiMH). / the battery type of the channel as an app type."""
      code = self._st(kanal)["typ"]
      t = self.b.typ_nach_code(code) if code is not None else (self.b.akkutypen[0] if self.b.akkutypen else None)
      return treiberdatei.AKKUTYP_APP.get(t["app"], AKKU_TYP_NICD_NIMH) if t else AKKU_TYP_NICD_NIMH

   def read_KanStatus(self, kanal):
      """Kanal aktiv? („s“ beginnt mit 1; gedrosselt abgefragt). / is the channel active? ("s" starts with 1)."""
      s = self._gedrosselt(kanal, "s")
      self._aktiv[kanal] = s.strip()[:1] == "1"
      return KSTAT_AKTIV if self._aktiv[kanal] else KSTAT_INAKTIV

   def read_AkStatus(self, kanal):
      """Akkuzustand aus Zustandsbuchstabe und Spannung (≥ 0,1 V = Akku steckt).
      EN: battery state from the state letter and the voltage (≥ 0.1 V = a battery is inserted)."""
      z = self._zustand.get(kanal)
      if self._aktiv.get(kanal):
         if z in ("L", "E", " "):     # „ “ = Spannungsmessung, Programm läuft weiter / measuring, still running
            return AKSTAT_AKKU_ANG
         return AKSTAT_AKKU_VOLL         # aktiv ohne Laden/Entladen: Erhaltung / active, idle: trickle
      return AKSTAT_AKKU_ANG if self._u.get(kanal, 0.0) >= 0.1 else AKSTAT_KEIN_AKKU

   def read_IRichtg(self, kanal):
      z = self._zustand.get(kanal)
      return STRR_LADEN if z == "L" else (STRR_ENTLADEN if z == "E" else STRR_UNDEF)

   def read_Mess(self, kanal):
      """Wie ALC 7000: [U in mV, I in mA, C in 10 mAh]. / as ALC 7000: [U mV, I mA, C in 10 mAh]."""
      t = self._gedrosselt(kanal, "w")
      try:
         st, u, i, c = messwert_lesen(t)
      except ValueError as e:
         raise Rs232Error(str(e))
      if st == " " and self._aktiv.get(kanal) and kanal in self._letzte_mess:
         # Akku-Spannungsmessung während eines Programms: nicht als Meßpunkt werten, letzten Wert halten
         # battery voltage measurement during a program: not a data point, keep the last value
         return list(self._letzte_mess[kanal])
      self._zustand[kanal] = st
      self._u[kanal] = u / 1000.0
      self._letzte_mess[kanal] = (u, i, c)
      return [u, i, c]

   def _gedrosselt(self, kanal, befehl):
      """Lesebefehl höchstens alle ABFRAGE_MIN_S Sekunden wirklich senden. / send a read at most every ABFRAGE_MIN_S."""
      z = self._zuletzt.get((kanal, befehl))
      if z and self.ABFRAGE_MIN_S > 0 and time.monotonic() - z[0] < self.ABFRAGE_MIN_S:
         return z[1]
      self._waehlen(kanal)
      if befehl == "w" and self.b.kanaele > 1:
         self.anfrage("k")            # 7010/9010: erst „k“, dann „w“ (LogView) / first "k", then "w"
      t = self.anfrage(befehl)
      self._zuletzt[(kanal, befehl)] = (time.monotonic(), t)
      return t

   def temperaturen(self, frisch=False):
      return None                      # die ALM liefern keine Temperatur / no temperature

   # ------------------------------------------------------------------ Schreiben / writing
   def _vormerken(self, kanal, feld, wert):
      self._offen_werte.setdefault(kanal, {})[feld] = wert

   def write_AKTyp(self, kanal, typ, chemie=""):
      """Akkutyp vormerken (gesendet wird mit dem Programm); gesperrte Typen werden abgewiesen.
      EN: notes the battery type (it is sent with the program); locked types are refused."""
      g = self.b.typ_nach_app(typ, chemie)
      if g is None:
         raise Rs232Error("Akkutyp „%s“ kann das %s nicht laden" % (dict_akku_typ.get(typ, typ), self.b.name))
      self._typ_gesperrt(self.b.typ_nach_code(g))
      self._vormerken(kanal, "typ", g)

   def _typ_gesperrt(self, t):
      """Mac-App 0.4.0: Akkutyp mit akkutypen[].schreiben_gesperrt – Schreibbefehle auch nach der allgemeinen Freigabe
      gesperrt, bis der Gerätetest die Frage klärt. / type locked for writing even after the general unlock."""
      if t and t.get("schreiben_gesperrt"):
         raise Rs232Error("%s am %s: %s" % (t.get("name"), self.b.name, t["schreiben_gesperrt"]))

   def write_AnzZellen(self, kanal, n):
      self._vormerken(kanal, "zellen", int(n))

   def write_CNenn(self, kanal, ah):
      self._vormerken(kanal, "kap", float(ah))

   def write_ILad(self, kanal, a):
      self._vormerken(kanal, "ilad", float(a))

   def write_IEntl(self, kanal, a):
      self._vormerken(kanal, "ientl", float(a))

   def strom_befehl(self, a, kap):
      """I-Befehl für einen Strom in A: C/20, C/10, C/5, C/1, wenn der Strom genau dazu paßt, sonst manuell (mA).
      „Super schnell“ wählt die App nie von sich aus (nur mit Temperaturfühler, am Gerät).
      I command for a current: C/n if it matches exactly, else manual (mA); never "super" automatically."""
      modi = self.b.strom.get("modi", [])
      for m, n in (("C/20", 20), ("C/10", 10), ("C/5", 5), ("C/1", 1)):
         if m in modi and kap and abs(a - kap / n) <= max(0.0005, 0.005 * a):
            return "I", "C%d" % n
      if "manuell" not in modi:
         raise Rs232Error("Das %s kann %s A nicht einstellen (nur %s)" % (self.b.name, _z(a), ", ".join(modi)))
      return "I", "M%d" % max(1, int(round(a * 1000)))

   def write_Progr(self, kanal, programm):
      """Akkudaten, Strom, Funktion und Akkutyp senden (P, I, F, T). Nur im Ruhezustand.
      send battery data, current, function and type (P, I, F, T); only when idle."""
      pr = self.b.prog_nach_app(programm)
      if pr is None:
         raise Rs232Error("Programm wird von diesem Gerät nicht unterstützt")
      self._waehlen(kanal)
      if self.anfrage("s").strip()[:1] == "1":
         raise Rs232Error("Kanal %d arbeitet noch – erst beenden" % kanal)
      st = dict(self._st(kanal))
      offen = self._offen_werte.pop(kanal, {})
      st.update(offen)
      if not offen and not (st["kap"] > 0 and st["zellen"]):
         # Mac-App 0.5.1: nur das Programm wechseln – Kapazität und Strom sind der App unbekannt (am Gerät
         # eingestellt), also nichts davon senden statt 0 Ah / 1 mA / only switch the program, never send unknown values
         self.anfrage("F", chr(int(pr["code"])), schreiben=True)
         return
      if st["typ"] is None:
         st["typ"] = int(self.b.akkutypen[0]["code"])
      t = self.b.typ_nach_code(st["typ"])
      self._typ_gesperrt(t)
      erlaubt = t.get("programme")
      if erlaubt and pr["app"] not in erlaubt:
         raise Rs232Error("Programm „%s“ ist für %s nicht erlaubt" % (pr["name"], t.get("name")))
      korr = []
      kap10 = int(round(st["kap"] * 100))             # Nennkapazität in 10 mAh / capacity in 10 mAh
      n = stufen(st["zellen"] or 1, t.get("u_nenn", 1200), t.get("stufe_v", 1.2))
      self.anfrage("P", "%d,%d" % (kap10, n), schreiben=True)
      if self.b.strom.get("getrennt"):
         self.anfrage("I", "L%d" % max(1, int(round(st["ilad"] * 1000))), schreiben=True)
         self.anfrage("I", "E%d" % max(1, int(round(st["ientl"] * 1000))), schreiben=True)
      else:
         # ein gemeinsamer Strom für Laden und Entladen; beim reinen Entladen zählt der Entladestrom
         # one shared current for charge and discharge; for discharge only the discharge current counts
         a = st["ientl"] if pr["app"] == "entladen" else st["ilad"]
         if pr["app"] not in ("laden", "entladen") and st["ientl"] and abs(st["ientl"] - st["ilad"]) > 0.0005:
            korr.append("ein gemeinsamer Strom für Laden und Entladen: %s A" % _z(a))
         c, p = self.strom_befehl(a, st["kap"])
         self.anfrage(c, p, schreiben=True)
      self.anfrage("F", chr(int(pr["code"])), schreiben=True)
      if len(self.b.akkutypen) > 1:
         # T nur an Geräte mit mehreren Akkutypen (ALMWIN 1.20 schickt T nur an das ALM 7010)
         self.anfrage("T", chr(int(t["code"])), schreiben=True)
      self._stand[kanal] = st
      self._korrektur[kanal] = ("Hinweis: " + ", ".join(korr)) if korr else ""

   def write_KanAktivieren(self, kanal, aktion):
      """Kanal starten („S 1“, vorgemerkte Werte vorher senden) oder stoppen („S 0“).
      EN: starts the channel ("S 1", sends the noted values first) or stops it ("S 0")."""
      self._waehlen(kanal)
      if aktion:
         if self._offen_werte.get(kanal):
            self.write_Progr(kanal, self.read_Progr(kanal))
         self.anfrage("S", "1", schreiben=True)
      else:
         self.anfrage("S", "0", schreiben=True)

   def korrektur_text(self, kanal):
      return self._korrektur.pop(kanal, "")

   # ------------------------------------------------------------------ Grenzen / limits
   def kanalgrenze(self, k, unenn, laden=True):
      """Höchststrom (A) für Kanal k bei dieser Nennspannung, begrenzt durch den manuellen Höchstwert.
      EN: the maximum current (A) for channel k at this nominal voltage, limited by the manual maximum."""
      g = self.b.grenzen.get(k)
      if not g:
         return 1.0
      erg = treiberdatei.kanal_hoechststrom(g, unenn, laden)
      mx = self.b.strom.get("manuell_max_laden" if laden else "manuell_max_entladen") or self.b.strom.get("manuell_max")
      return min(erg, float(mx)) if mx else erg

   def nachbar(self, k):
      return self.b.geteilt.get(k)

   def endstufen_paar(self, k):
      return self.b.endstufen.get(k)

   def start_pruefen(self, kanal):
      """Startprüfung: Text mit Hinderungsgründen (leer = Start erlaubt), z. B. unbekannter Typ, Zellenzahl, Strom.
      EN: start check: text with the reasons against a start (empty = allowed), e.g. unknown type, cells, current."""
      m = ""
      nr = getattr(kanal, "kanalnummer", 1)
      code = self.b.typ_nach_app(kanal.AKTyp)
      t = self.b.typ_nach_code(code) if code is not None else None
      if t is None:
         return "Das %s kennt den Akkutyp „%s“ nicht.\n" % (self.b.name, dict_akku_typ.get(kanal.AKTyp, "?"))
      if t.get("schreiben_gesperrt"):
         m += "%s: %s\n" % (t.get("name"), t["schreiben_gesperrt"])
      zm = t.get("zellen_max")
      if isinstance(zm, list) and zm:
         zm = zm[min(nr, len(zm)) - 1]
      if zm and kanal.AnzZellen and kanal.AnzZellen > int(zm):
         m += "Höchstens %d Zellen %s an Kanal %d.\n" % (int(zm), t["name"], nr)
      umax = dict_akku_uzelle_max.get(kanal.AKTyp, 1.6)
      if kanal.AnzZellen and kanal.UMess > umax * kanal.AnzZellen:
         m += "Akkuspannung zu hoch.\n"
      kd = self.b.daten.get("kanaele", {})
      kap = kd.get("kapazitaet")
      if kap and kanal.CNenn:
         lo, hi = kap[min(nr, len(kap)) - 1]
         if not lo - 1e-9 <= kanal.CNenn <= hi + 1e-9:
            m += "Nennkapazität außerhalb %s–%s Ah.\n" % (_z(float(lo)), _z(float(hi)))
      unenn = getattr(kanal, "UNenn", 0) or 0
      if not unenn and kanal.AnzZellen:
         # Mac-App 0.8.7 (P12): ohne Nennspannung aus Zellen × Zellennennspannung rechnen, damit die Stromstufe
         # (i_stufen) auch dann greift / 0.8.7: without nominal voltage use cells × cell voltage so i_stufen applies
         unenn = int(kanal.AnzZellen) * float(t.get("u_nenn", 1200)) / 1000.0
      smin = kd.get("strom_min")
      for wert, art, laden in ((kanal.ILad, "Ladestrom", True), (kanal.IEntl, "Entladestrom", False)):
         if not wert:
            continue
         if smin and wert < smin[min(nr, len(smin)) - 1] - 1e-6:
            m += "%s unter dem Mindeststrom des Kanals (%s A).\n" % (art, _z(float(smin[min(nr, len(smin)) - 1])))
         g = self.kanalgrenze(nr, unenn, laden)
         if wert > g + 0.0005:
            m += "%s größer %s A.\n" % (art, _z(g))
         # Über C/1 nur „Super schnell“ mit Temperaturfühler – das stellt man am Gerät ein (PMess4Win bricht ab)
         # above C/1 only "super fast" with a temperature sensor – set at the device (PMess4Win aborts)
         if kanal.CNenn and wert > kanal.CNenn + 0.0005:
            m += "%s über C/1 – beim ALM nur als „Super schnell“ mit Temperaturfühler, am Gerät einzustellen.\n" % art
      # Mac-App 0.4.1: Entladeleistung (ALM 9010: höchstens 150 W, LogView-Forum) / discharge power limit
      pmax = kd.get("entladeleistung_max_w")
      u_akku = max(float(unenn or 0), float(getattr(kanal, "UMess", 0) or 0))
      if pmax and kanal.IEntl and u_akku * kanal.IEntl > float(pmax) + 0.01:
         m += "Entladeleistung %s W über %s W – Entladestrom höchstens %s A.\n" % (
            _z(round(u_akku * kanal.IEntl, 1)), _z(float(pmax)), _z(round(float(pmax) / u_akku, 2)))
      return m


def _z(x):
   return ("%.3f" % x).rstrip("0").rstrip(".").replace(".", ",") if isinstance(x, float) else str(x)


# Schreibende Methoden über die gemeinsame Schreibsperre / write methods through the shared write lock
def _sperren():
   from .treiber import _schreibsperre
   for n in [n for n in dir(AlmTreiber) if n.startswith("write_")]:
      setattr(AlmTreiber, n, _schreibsperre(getattr(AlmTreiber, n)))


_sperren()
