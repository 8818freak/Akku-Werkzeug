# -*- coding: utf-8 -*-
# Mac-App 3.9: Treibertestmodus – Ablauf ohne Oberfläche (die Oberfläche steht in treibertestdialog.py).
# Mac app 3.9: driver test mode – logic without UI (the UI is in treibertestdialog.py).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# 1. Lesetest: alle Lesebefehle des Treibers, je Befehl Rohdaten (hex/ASCII) und Deutung; der Nutzer vergleicht
#    mit der Geräteanzeige und urteilt je Feld „stimmt“ / „falsch“ / „weiß nicht“.
# 2. Schreibtest (nur mit Freigabe): ein harmloser Wert wird geändert, gegengelesen, sofort zurückgestellt und das
#    Zurückstellen geprüft. Ladevorgänge nur als ausdrücklich gewählter Kurztest mit kleinem Strom.
# 3. Mitschnitt aller gesendeten/empfangenen Bytes.
# 4. Bericht als .treibertest (TOML) ohne persönliche Daten: Seriennummer nur als Hash, in Rohdaten geschwärzt.
#    „Am Gerät bestätigt“ wird lokal getrennt vom Treiberinhalt gespeichert (Treibertests.json) – der Treiber-Hash
#    und damit eine Freigabe bleiben unberührt.
# 5. Prüfpunkte aus der Treiberdatei ([[pruefpunkte]]): offene Widersprüche als geführte Fragen.
#
# 1. read test with raw data and interpretation, judged per field; 2. write test only when unlocked (change a
# harmless value, read back, restore, verify); 3. capture of all bytes; 4. report without personal data, local
# "confirmed at the device" store separate from the driver; 5. check points from the driver file.

import datetime
import hashlib
import json
import os
import time

from .alccore import *

FORMAT = "akku-werkzeug-treibertest"
ENDUNG = ".treibertest"
URTEILE = {"ok": "stimmt", "falsch": "falsch", "unklar": "weiß nicht"}


# ------------------------------------------------------------------------------ Mitschnitt / capture
class Mitschnitt(object):
   """Hängt sich zwischen Treiber und Schnittstelle und zeichnet jeden Lese-/Schreibvorgang auf.
   sits between driver and port and records every read/write."""

   def __init__(self, ser):
      """Umhüllt die echte Schnittstelle „ser“; Einträge sind (zeit, "tx"/"rx", bytes).
      Wraps the real port "ser"; entries are (time, "tx"/"rx", bytes)."""
      self.ser = ser
      self.eintraege = []          # (zeit, "tx"/"rx", bytes)
      self.marke = 0

   def write(self, b):
      self.eintraege.append((time.time(), "tx", bytes(b)))
      return self.ser.write(b)

   def read(self, n=1):
      """Liest und hängt aufeinanderfolgende Empfangsbytes an einen rx-Eintrag an (Treiber lesen byteweise).
      Reads and appends consecutive received bytes to one rx entry (drivers read byte by byte)."""
      r = self.ser.read(n)
      if r:
         if self.eintraege and self.eintraege[-1][1] == "rx":
            z, _, alt = self.eintraege[-1]
            self.eintraege[-1] = (z, "rx", alt + bytes(r))
         else:
            self.eintraege.append((time.time(), "rx", bytes(r)))
      return r

   def austausch(self, rahmen, befehl, antwort=True, *rest):
      """Mac-App 0.5.0: zeichnet einen Austausch der Rahmen-Transporte auf (SkyRC MC3000, USB-HID/BLE).
      Records one exchange of the frame transports."""
      for r in (rahmen if isinstance(rahmen, (list, tuple)) else [rahmen]):
         self.eintraege.append((time.time(), "tx", bytes(r)))
      a = self.ser.austausch(rahmen, befehl, antwort, *rest)
      if a:
         self.eintraege.append((time.time(), "rx", bytes(a)))
      return a

   def __getattr__(self, name):
      return getattr(self.ser, name)

   def seit_marke(self):
      """(tx, rx) seit der letzten Marke; setzt die Marke neu. / bytes since the last mark."""
      tx = b"".join(e[2] for e in self.eintraege[self.marke:] if e[1] == "tx")
      rx = b"".join(e[2] for e in self.eintraege[self.marke:] if e[1] == "rx")
      self.marke = len(self.eintraege)
      return tx, rx


def _ser_attribut(co):
   """Name des Attributs, in dem der Treiber seine Schnittstelle hält (oder None).
   Name of the attribute holding the driver's port (or None)."""
   for a in ("ser", "__ser__", "tr"):
      if getattr(co, a, None) is not None:
         return a
   return None


def mitschnitt_an(co):
   """Mitschnitt einschalten (mehrfacher Aufruf schadet nicht). / switch capture on (calling it again is harmless)."""
   a = _ser_attribut(co)
   if a is None:
      return None
   s = getattr(co, a)
   if not isinstance(s, Mitschnitt):
      s = Mitschnitt(s)
      setattr(co, a, s)
   return s


def mitschnitt_aus(co):
   """Mitschnitt ausschalten, die echte Schnittstelle kommt zurück. / switch capture off, the real port is restored."""
   a = _ser_attribut(co)
   if a and isinstance(getattr(co, a), Mitschnitt):
      setattr(co, a, getattr(co, a).ser)


def hexascii(b):
   """Hex und ASCII nebeneinander, z. B. „02 75 03 |.u.|“. / hex and ASCII side by side."""
   if not b:
      return ""
   return "%s  |%s|" % (" ".join("%02X" % x for x in b), "".join(chr(x) if 32 <= x < 127 else "." for x in b))


def schwaerzen(b, sn):
   """Seriennummer in Rohdaten durch „*“ ersetzen (Datenschutz im Bericht). / blank out the serial number in raw data."""
   sn = (sn or "").strip()
   if len(sn) >= 4 and b:
      b = bytes(b).replace(sn.encode("latin-1", "replace"), b"*" * len(sn))
      # Mac-App 0.5.0: Maschinen-ID als Hex-Text (MC3000) auch in Rohbytes schwärzen / also blank raw id bytes
      if len(sn) >= 8 and len(sn) % 2 == 0 and all(c in "0123456789ABCDEFabcdef" for c in sn):
         roh = bytes.fromhex(sn)
         b = b.replace(roh, b"\x00" * len(roh))
   return b


def sn_hash(sn):
   sn = (sn or "").strip()
   return hashlib.sha256(("akku-werkzeug|" + sn).encode("utf-8")).hexdigest()[:16] if sn else ""


# ------------------------------------------------------------------------------ Lesetest / read test
def _z(x, n=3):
   """Zahl mit Dezimalkomma ohne Endnullen. / number with decimal comma, no trailing zeros."""
   if isinstance(x, float):
      return ("%.*f" % (n, x)).rstrip("0").rstrip(".").replace(".", ",")
   return str(x)


def _kanaele(co):
   """Kanalnummern 1 … n laut Treiberdatei (im Zweifel nur 1). / channel numbers 1 … n from the driver file (else 1)."""
   try:
      return list(range(1, int(co.b.kanaele) + 1))
   except Exception:
      return [1]


def lese_schritte(co):
   """Liste der Lesebefehle: dict(id, titel, befehl, fn) – fn() liefert [(feld_id, name, deutung)].
   list of read steps; fn() returns [(field_id, name, interpretation)]."""
   b = co.b
   s = []

   def verb():
      """Schritt „Gerät erkennen“. / step "detect device"."""
      v = co.verbinden()
      return [("kennung", "Kennung", v.get("kennung", "")), ("version", "Firmware/Variante", v.get("version", "")),
              ("kanaele", "Kanäle", str(v.get("kanaele", "")))] + (
         [("hinweis", "Hinweis des Treibers", v["hinweis"])] if v.get("hinweis") else [])
   s.append(dict(id="verbinden", titel="Gerät erkennen", befehl="Kennung/Firmware", fn=verb,
                 vergleich="Typenschild bzw. Einschaltanzeige des Geräts"))

   for k in _kanaele(co):
      if hasattr(co, "_params"):
         def p(k=k):
            co._params(k, frisch=True)
            return [("K%d.p" % k, "Kanalparameter gelesen", "ja")]
         s.append(dict(id="K%d.p" % k, titel="Kanal %d: Kanalparameter" % k, befehl="p", fn=p, vergleich=""))

      def kan(k=k):
         """Einstellungen des Kanals k lesen (k als Vorgabewert gebunden). / read settings of channel k (k bound as default)."""
         f = []
         st = co.read_KanStatus(k)
         f.append(("K%d.status" % k, "Kanalstatus", "aktiv" if st == KSTAT_AKTIV else "inaktiv (%s)" % st))
         pr = co.read_Progr(k)
         f.append(("K%d.programm" % k, "Programm", dict_programme.get(pr, str(pr))))
         t = co.read_AKTyp(k)
         f.append(("K%d.akkutyp" % k, "Akkutyp", dict_akku_typ.get(t, str(t))))
         f.append(("K%d.zellen" % k, "Zellen", str(co.read_AnzZellen(k))))
         f.append(("K%d.kapazitaet" % k, "Nennkapazität", _z(float(co.read_CNenn(k))) + " Ah"))
         f.append(("K%d.ilad" % k, "Ladestrom", _z(float(co.read_ILad(k))) + " A"))
         f.append(("K%d.ientl" % k, "Entladestrom", _z(float(co.read_IEntl(k))) + " A"))
         return f
      s.append(dict(id="K%d.einstellung" % k, titel="Kanal %d: Einstellungen" % k, befehl="Status/Programm/Akku",
                    fn=kan, vergleich="Kanalanzeige am Gerät (Programm, Akkutyp, Zellen, Kapazität, Ströme)"))

      def mess(k=k):
         """Meßwerte des Kanals k in V/A/Ah. / readings of channel k in V/A/Ah."""
         m = co.read_Mess(k)
         return [("K%d.spannung" % k, "Spannung", _z(m[0] / 1000.0) + " V"),
                 ("K%d.strom" % k, "Strom", _z(m[1] / 1000.0) + " A"),
                 ("K%d.ladung" % k, "Kapazitätszähler", _z(m[2] / 100.0) + " Ah")]
      # Mac-App 0.9.2: Befehl je Protokoll richtig anzeigen (ALC 8xxx liest mit „m“, MC3000 mit 0x55; bisher stand
      # immer „w“ da). / show the right command per protocol (ALC 8xxx reads with "m", MC3000 with 0x55; so far
      # it always said "w").
      bef = {"alc7000": "w", "elv-alm": "w", "skyrc-mc3000": "0x55"}.get(b.protokoll, "m")
      s.append(dict(id="K%d.mess" % k, titel="Kanal %d: Meßwerte" % k, befehl=bef, fn=mess,
                    vergleich="Spannung/Strom/Kapazität im Display (kleine Abweichungen durch den Zeitversatz sind normal)"))

   if b.kann("temperaturen") and hasattr(co, "temperaturen"):
      def temp():
         """Temperaturen frisch lesen (ohne Zwischenspeicher). / read temperatures fresh (no cache)."""
         t = co.temperaturen(frisch=True) or {}
         f = lambda v: "kein Fühler" if v is None else _z(float(v), 1) + " °C"
         return [("temp.%s" % n, "Temperatur %s" % n, f(t.get(n))) for n in ("akku", "trafo", "kuehler")]
      s.append(dict(id="temp", titel="Temperaturen", befehl="Temperaturen", fn=temp, vergleich="Temperaturanzeige am Gerät"))

   if hasattr(co, "parameter_gruppen"):
      try:
         gruppen = co.parameter_gruppen()
      except Exception:
         gruppen = []
      for art, titel, satz in gruppen:
         def par(art=art, satz=satz):
            """Eine Parametergruppe lesen und je Feld deuten. / read one parameter group and interpret each field."""
            w = co.parameter_lesen(art)
            erg = []
            for fd in satz.felder:
               if fd.name in w:
                  try:
                     d = fd.anzeige(w[fd.name])
                  except Exception:
                     d = w[fd.name]
                  erg.append(("param.%s.%s" % (art, fd.name), fd.titel, "%s %s" % (_z(d) if not isinstance(d, str) else d,
                                                                                    getattr(fd, "einheit", "") or "")))
            return erg
         s.append(dict(id="param.%s" % art, titel="Parameter: %s" % titel, befehl=art, fn=par,
                       vergleich="Einstellungsmenü des Geräts"))

   if b.kann("echtzeituhr") and hasattr(co, "uhr_lesen"):
      s.append(dict(id="uhr", titel="Uhr", befehl="c", vergleich="Uhrzeit am Gerät",
                    fn=lambda: [("uhr", "Uhrzeit", co.uhr_lesen().strftime("%d.%m.%Y %H:%M:%S"))]))
   if b.kann("transponder") and hasattr(co, "aktiver_akku_lesen"):
      s.append(dict(id="aktiv", titel="Aktiver Akku", befehl="n", vergleich="aktiver Akku am Gerät",
                    fn=lambda: [("aktiv", "Aktiver Datenbankplatz", str(co.aktiver_akku_lesen() + 1))]))
   if b.kann("datenbank") and hasattr(co, "db_lesen"):
      def db():
         """Datenbankplatz 1 des Geräts lesen. / read slot 1 of the device database."""
         e = co.db_lesen(0)
         return [("db.1.name", "Datenbankplatz 1: Name", e.name or "(leer)"),
                 ("db.1.zellen", "Datenbankplatz 1: Zellen", str(e.zellen or 0))]
      s.append(dict(id="db", titel="Gerätedatenbank (Platz 1)", befehl="d", fn=db, vergleich="Akkuspeicher Platz 1 am Gerät"))
   if b.protokoll == "skyrc-mc3000":
      # Mac-App 0.5.0: Zusatzwerte des MC3000 je Schacht / extra values per slot
      for k in _kanaele(co):
         def zus(k=k):
            m = co.messung(k, frisch=True)
            f = [("K%d.zustand" % k, "Zustand", "%d %s" % (m["zustand"], co.zustand_text(k))),
                 ("K%d.laufzeit" % k, "Laufzeit", "%d s" % m["zeit"]),
                 ("K%d.temp" % k, "Schachttemperatur", "–" if m.get("t_akku") is None else _z(float(m["t_akku"]), 1)),
                 ("K%d.ri" % k, "Innenwiderstand", "%d mΩ" % m["ri"])]
            if co.art == "usb":
               p = co.programm(k, frisch=True)
               f += [("K%d.ladeschluss" % k, "Ladeschluß/Lagerspannung", _z(p["u_lade"] / 1000.0) + " V"),
                     ("K%d.entladeschluss" % k, "Entladeschluß", _z(p["u_entl"] / 1000.0) + " V"),
                     ("K%d.abschalttemp" % k, "Abschalttemperatur",   # 0.8.7: in Geräteeinheit / in device unit
                      "%d %s" % (p["t_ab"], "°F" if p.get("t_einheit") == 1 else "°C")),
                     ("K%d.zeitgrenze" % k, "Zeitgrenze", "aus" if not p["zeit_ab"] else "%d min" % p["zeit_ab"])]
            return f
         s.append(dict(id="K%d.mc3000" % k, titel="Schacht %d: Zusatzwerte" % k, befehl="0x55/0x5F", fn=zus,
                       vergleich="Schachtanzeige am MC3000 (Zustand, Zeit, Temperatur, IR, Programmwerte)"))
   if b.protokoll == "elv-alm":
      s.append(dict(id="alm.i", titel="Stromvorgabe", befehl="i", vergleich="Stromeinstellung am Gerät",
                    fn=lambda: [("alm.i", "Stromvorgabe (roh)", str(co.anfrage("i")))]))
      s.append(dict(id="alm.a", titel="Anzeige", befehl="a", vergleich="Anzeigeart am Gerät",
                    fn=lambda: [("alm.a", "Anzeigeart (roh)", str(co.anfrage("a")))]))
   return s


def schritt_ausfuehren(co, schritt, sn=""):
   """Einen Leseschritt ausführen. Liefert dict(id, titel, befehl, tx, rx, felder, fehler).
   Runs one read step and returns its fields and the blanked raw bytes."""
   m = mitschnitt_an(co)
   if m:
      m.seit_marke()
   fehler = ""
   felder = []
   try:
      felder = schritt["fn"]()
   except Exception as e:
      fehler = getattr(e, "value", None) or str(e)
   tx, rx = m.seit_marke() if m else (b"", b"")
   return dict(id=schritt["id"], titel=schritt["titel"], befehl=schritt["befehl"], vergleich=schritt.get("vergleich", ""),
               tx=schwaerzen(tx, sn), rx=schwaerzen(rx, sn), felder=felder, fehler=fehler)


# ------------------------------------------------------------------------------ Schreibtest / write test
def schreibtest_moeglich(co, sn=""):
   """(art, text) des harmlosen Schreibtests oder (None, Grund). / kind of the harmless write test or reason."""
   from . import sammlungen
   if not sammlungen.schreiben_freigegeben(co.b, sn):
      return None, "Schreiben ist für diesen Treiber noch nicht freigegeben (Gerät → Ungeprüften Treiber freigeben)."
   if co.b.protokoll == "skyrc-mc3000":
      return None, ("Beim MC3000 gibt es keinen harmlosen, gegenlesbaren Wert – Schreiben heißt dort ein Programm in "
                    "einen Schacht legen. Bitte stattdessen den Kurztest mit einem eingelegten Akku nutzen.")
   if co.b.protokoll == "elv-alm":
      return "alm-anzeige", "Anzeigeart (Befehl A) umschalten, mit „a“ gegenlesen und zurückstellen."
   if hasattr(co, "parameter_gruppen"):
      for art, titel, satz in co.parameter_gruppen():
         g = co.b.parameter.get(art, {})
         if g.get("schreiben") and not g.get("nur_lesen") and any(f.name == "kontrast" for f in satz.felder):
            return "kontrast:%s" % art, "Displaykontrast (Gruppe %s) um eins ändern, gegenlesen und zurückstellen." % art
      return None, "Der Treiber hat keinen harmlosen, gegenlesbaren Wert (z. B. Displaykontrast)."
   if hasattr(co, "write_CNenn") and hasattr(co, "read_CNenn"):
      return "cnenn", "Nennkapazität eines nicht laufenden Kanals um 0,01 Ah ändern, gegenlesen und zurückstellen."
   return None, "Kein Schreibtest für dieses Protokoll."


def schreibtest(co, art, sn=""):
   """Harmlosen Wert ändern → gegenlesen → zurückstellen → prüfen. Liefert dict(schritte=[(text, ok)], ok, tx, rx).
   change a harmless value, read back, restore, verify."""
   m = mitschnitt_an(co)
   if m:
      m.seit_marke()
   schritte = []
   ok = False
   try:
      if art == "alm-anzeige":
         alt = str(co.anfrage("a")).strip() or "U"
         neu = "I" if alt != "I" else "U"
         schritte.append(("vorher: %s" % alt, True))
         co.anfrage("A", neu, schreiben=True)
         g = str(co.anfrage("a")).strip()
         schritte.append(("geändert auf %s, gelesen %s" % (neu, g), g == neu))
         co.anfrage("A", alt, schreiben=True)
         z = str(co.anfrage("a")).strip()
         schritte.append(("zurückgestellt auf %s, gelesen %s" % (alt, z), z == alt))
      elif art.startswith("kontrast:"):
         gr = art.split(":", 1)[1]
         w = co.parameter_lesen(gr)
         alt = w["kontrast"]
         fd = next(f for f in co.b.parameter_saetze[gr].felder if f.name == "kontrast")
         hoch = getattr(fd, "max", None)
         neu = alt + 1 if (hoch is None or alt < hoch) else alt - 1
         schritte.append(("vorher: Kontrast %s" % alt, True))
         g = co.parameter_schreiben(gr, dict(w, kontrast=neu))
         g = co.parameter_lesen(gr)["kontrast"]
         schritte.append(("geändert auf %s, gelesen %s" % (neu, g), g == neu))
         co.parameter_schreiben(gr, dict(w, kontrast=alt))
         z = co.parameter_lesen(gr)["kontrast"]
         schritte.append(("zurückgestellt auf %s, gelesen %s" % (alt, z), z == alt))
      elif art == "cnenn":
         k = next((k for k in _kanaele(co) if co.read_KanStatus(k) != KSTAT_AKTIV), None)
         if k is None:
            raise Exception("Alle Kanäle laufen – Schreibtest übersprungen")
         alt = round(float(co.read_CNenn(k)), 2)
         neu = round(alt + 0.01 if alt < 99 else alt - 0.01, 2)
         schritte.append(("Kanal %d vorher: %s Ah" % (k, _z(alt)), True))
         co.write_CNenn(k, neu)
         g = round(float(co.read_CNenn(k)), 2)
         schritte.append(("geändert auf %s Ah, gelesen %s Ah" % (_z(neu), _z(g)), abs(g - neu) < 0.005))
         co.write_CNenn(k, alt)
         z = round(float(co.read_CNenn(k)), 2)
         schritte.append(("zurückgestellt auf %s Ah, gelesen %s Ah" % (_z(alt), _z(z)), abs(z - alt) < 0.005))
      ok = all(x[1] for x in schritte) and len(schritte) == 3
   except Exception as e:
      schritte.append(("Fehler: %s" % (getattr(e, "value", None) or e), False))
   tx, rx = m.seit_marke() if m else (b"", b"")
   return dict(art=art, schritte=schritte, ok=ok, tx=schwaerzen(tx, sn), rx=schwaerzen(rx, sn))


# ------------------------------------------------------------------------------ Kurztest (nur ausdrücklich)
def kurztest_strom(co, kanal, kap_ah):
   """Kleiner Ladestrom: höchstens 50 mA und höchstens C/10 (der kleinere Wert), aber nicht unter dem Mindeststrom
   des Kanals (kleiner kann das Gerät nicht). Mac-App 0.9.2: Beschreibung an den Code angepaßt (stand „mindestens
   50 mA“, gemeint und gerechnet war immer der vorsichtige kleine Strom).
   small charge current: at most 50 mA and at most C/10 (the smaller value), but not below the channel minimum
   (the device cannot go lower). Mac app 0.9.2: description matched to the code (it said "at least 50 mA")."""
   smin = (co.b.daten.get("kanaele", {}).get("strom_min") or [0.05])
   lo = float(smin[min(kanal, len(smin)) - 1])
   return round(max(lo, min(0.05, kap_ah / 10.0)), 3)


def kurztest_starten(co, kanal, akkutyp, zellen, kap_ah):
   """Kurztest (nur ausdrücklich gewählt): Laden mit kleinem Strom starten, nur wenn der Kanal nicht läuft.
   Short test (only when chosen explicitly): start charging with a small current, only if the channel is idle."""
   if co.read_KanStatus(kanal) == KSTAT_AKTIV:
      raise Exception("Kanal %d läuft schon" % kanal)
   i = kurztest_strom(co, kanal, kap_ah)
   co.write_AKTyp(kanal, akkutyp)
   co.write_AnzZellen(kanal, zellen)
   co.write_CNenn(kanal, kap_ah)
   co.write_ILad(kanal, i)
   co.write_IEntl(kanal, i)
   co.write_Progr(kanal, PROG_LADEN)
   co.write_KanAktivieren(kanal, 1)
   return i


def kurztest_messen(co, kanal):
   m = co.read_Mess(kanal)
   return co.read_KanStatus(kanal), m


def kurztest_stoppen(co, kanal):
   co.write_KanAktivieren(kanal, 0)
   return co.read_KanStatus(kanal)


# ------------------------------------------------------------------------------ Prüfpunkte / check points
def pruefpunkte(b):
   """[[pruefpunkte]] der Treiberdatei: dict(id, frage, quellen, app, befehl). / check points of the driver."""
   return [p for p in (b.daten.get("pruefpunkte") or []) if isinstance(p, dict) and p.get("id") and p.get("frage")]


# ------------------------------------------------------------------------------ Bericht / report
def bericht(co, ergebnisse, urteile, schreib=None, kurz=None, punkte=None, mitschnitt=True, sn="", version="",
            praxis=None):
   """Bericht als dict (für tomlschreiber). urteile: feld_id → (urteil, bemerkung); punkte: id → (antwort, bemerkung);
   Mac-App 0.9.2: praxis = Abschnitt des geführten Praxistests (praxistest.bericht).
   report as dict; no personal data: serial only hashed, blanked in raw data; 0.9.2: praxis = practical test section."""
   from . import sammlungen
   b = co.b
   d = dict(format=FORMAT, formatversion=1,
            treiber=dict(schluessel=b.schluessel, name=b.name, protokoll=b.protokoll, status="ungeprüft" if b.ungeprueft else "geprüft",
                         hash=sammlungen.treiber_hash(b)),
            app=dict(name="Mathias Akku-Werkzeug", version=version or MAC_VERSION),
            datum=datetime.date.today().isoformat())
   kenn = next((f[2] for e in ergebnisse if e["id"] == "verbinden" for f in e["felder"] if f[0] == "kennung"), "")
   fw = next((f[2] for e in ergebnisse if e["id"] == "verbinden" for f in e["felder"] if f[0] == "version"), "")
   d["geraet"] = dict(kennung=kenn, firmware=fw, seriennummer_hash=sn_hash(sn))
   felder = []
   for e in ergebnisse:
      for fid, name, deut in e["felder"]:
         u, bem = urteile.get(fid, ("", ""))
         felder.append(dict(id=fid, name=name, deutung=str(deut), befehl=e["befehl"], urteil=u or "offen", bemerkung=bem or "",
                            roh_tx=hexascii(e["tx"]), roh_rx=hexascii(e["rx"])))
      if e["fehler"]:
         felder.append(dict(id=e["id"], name=e["titel"], deutung="", befehl=e["befehl"], urteil="fehler", bemerkung=e["fehler"],
                            roh_tx=hexascii(e["tx"]), roh_rx=hexascii(e["rx"])))
   d["feld"] = felder
   if schreib:
      d["schreibtest"] = dict(art=schreib["art"], ok=bool(schreib["ok"]), schritte=[t for t, _ in schreib["schritte"]],
                              ergebnisse=[bool(o) for _, o in schreib["schritte"]],
                              roh_tx=hexascii(schreib["tx"]), roh_rx=hexascii(schreib["rx"]))
   if kurz:
      d["kurztest"] = kurz
   if praxis and praxis.get("schritte"):
      d["praxistest"] = praxis
   if punkte:
      pp = {p["id"]: p for p in pruefpunkte(b)}
      d["pruefpunkt"] = [dict(id=i, frage=pp.get(i, {}).get("frage", ""), antwort=a, bemerkung=bem)
                         for i, (a, bem) in punkte.items() if a or bem]
   _text_schwaerzen(d, sn)
   if mitschnitt:
      m = mitschnitt_an(co)
      if m:
         d["mitschnitt"] = ["%s %s %s" % (datetime.datetime.fromtimestamp(z).strftime("%H:%M:%S.%f")[:-3], r,
                                          hexascii(schwaerzen(x, sn))) for z, r, x in m.eintraege[-2000:]]
   return d


def _text_schwaerzen(d, sn):
   """Seriennummer auch in Texten (Deutung, Bemerkung …) durch „*“ ersetzen. / blank the serial in texts too."""
   sn = (sn or "").strip()
   if len(sn) < 4:
      return d
   def gehe(x):
      """Geht rekursiv durch dicts/Listen. / walks recursively through dicts/lists."""
      if isinstance(x, dict):
         for k in x:
            x[k] = gehe(x[k])
         return x
      if isinstance(x, list):
         return [gehe(y) for y in x]
      if isinstance(x, str):
         return x.replace(sn, "*" * len(sn))
      return x
   return gehe(d)


def bericht_text(d):
   """Bericht als TOML-Text mit Kopfzeilen. / report as TOML text with header lines."""
   from . import tomlschreiber
   return tomlschreiber.dumps(d, kopf=[
      "Treibertest – Mathias Akku-Werkzeug (driver test report)",
      "Ohne persönliche Daten: Seriennummer nur als Hash, in Rohdaten geschwärzt.",
      "No personal data: serial number only hashed, blanked in raw data."])


def kurzmeldung(d, max_felder=40):
   """Mac-App 0.9.2: Treibertest-Ergebnis als EIN kurzer Text zum Kopieren (Community-Rückmeldung): Gerät, Firmware,
      Programmfassung, Treiberstand, Zählung der Urteile, Schreib-/Kurztest, Prüfpunkte und ein Rohdaten-Ausschnitt.
      Grundlage ist der schon geschwärzte Bericht d (Seriennummer nur als Hash) – also ohne persönliche Daten.
      0.9.2: driver test result as ONE short text for copying (community feedback), based on the already blanked
      report d (serial only hashed) – so without personal data."""
   g, tr, app = d.get("geraet") or {}, d.get("treiber") or {}, d.get("app") or {}
   felder = d.get("feld") or []
   z = {u: sum(1 for f in felder if f.get("urteil") == u) for u in ("ok", "falsch", "unklar", "offen", "fehler")}
   zeilen = ["Treibertest / driver test – %s %s" % (app.get("name", ""), app.get("version", "")),
             "Gerät / device: %s (%s), Kennung / id: %s, Firmware: %s" % (tr.get("name", ""), tr.get("schluessel", ""),
                                                                          g.get("kennung", ""), g.get("firmware", "")),
             "Treiber / driver: %s, Stand / hash %s, Datum / date %s" % (tr.get("status", ""), str(tr.get("hash", ""))[:12],
                                                                          d.get("datum", "")),
             "Urteile / verdicts: stimmt/ok %(ok)d · falsch/wrong %(falsch)d · unklar/unsure %(unklar)d · "
             "offen/open %(offen)d · Fehler/error %(fehler)d" % z]
   if d.get("schreibtest"):
      s = d["schreibtest"]
      zeilen.append("Schreibtest / write test (%s): %s" % (s.get("art", ""), "bestanden / passed" if s.get("ok")
                                                          else "nicht bestanden / failed"))
   if d.get("kurztest"):
      zeilen.append("Kurztest / short test: %s" % d["kurztest"])
   # Mac-App 0.9.2: geführter Praxistest – je Schritt Ergebnis und Befunde / guided practical test – result per step
   if d.get("praxistest"):
      p = d["praxistest"]
      zeilen.append("Praxistest / practical test: Kanal/channel %s, %s Zelle(n)/cell(s), %s Ah, %s A, %s" % (
         p.get("kanal", ""), p.get("zellen", ""), p.get("kap_ah", ""), p.get("strom_a", ""), p.get("modus", "")))
      for s in p.get("schritte") or []:
         zeilen.append("  %s: %s%s" % (s.get("id", ""), s.get("ergebnis", ""),
                                      (" – " + "; ".join(s.get("zeilen") or [])) if s.get("zeilen") else ""))
   for p in d.get("pruefpunkt") or []:
      zeilen.append("Prüfpunkt / check point %s: %s %s" % (p.get("id", ""), p.get("antwort", ""), p.get("bemerkung", "")))
   zeilen.append("Rohdaten-Ausschnitt / raw data excerpt:")
   for f in felder[:max_felder]:
      zeilen.append("  %s [%s] %s = %s → %s%s" % (f.get("id", ""), f.get("befehl", ""), f.get("name", ""),
                                                 f.get("deutung", ""), f.get("urteil", ""),
                                                 (" (" + f["bemerkung"] + ")") if f.get("bemerkung") else ""))
      if f.get("roh_rx"):
         zeilen.append("     rx: %s" % str(f["roh_rx"])[:120])
   if len(felder) > max_felder:
      zeilen.append("  … %d weitere Felder im vollständigen Bericht / more fields in the full report" %
                    (len(felder) - max_felder))
   return "\n".join(zeilen)


def bericht_pruefen(text):
   """Fehlerliste für einen .treibertest-Text. / error list for a report text."""
   import tomllib
   try:
      d = tomllib.loads(text)
   except Exception as e:
      return ["kein gültiges TOML: %s" % e]
   f = []
   if d.get("format") != FORMAT:
      f.append("format muß „%s“ sein" % FORMAT)
   if not isinstance(d.get("treiber"), dict) or not d["treiber"].get("schluessel"):
      f.append("treiber.schluessel fehlt")
   for x in d.get("feld", []):
      if x.get("urteil") not in ("ok", "falsch", "unklar", "offen", "fehler"):
         f.append("feld %s: urteil „%s“ unbekannt" % (x.get("id"), x.get("urteil")))
   if "seriennummer" in (d.get("geraet") or {}):
      f.append("geraet.seriennummer darf nicht enthalten sein (nur seriennummer_hash)")
   return f


# ------------------------------------------------------------------------------ lokale Bestätigungen
def _bestaetigt_datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Treibertests.json")


def bestaetigungen(schluessel):
   """{feld_id: dict(urteil, datum, firmware)} – am Gerät bestätigte Felder dieses Treibers (lokal).
   fields of this driver confirmed at a device (local)."""
   try:
      with open(_bestaetigt_datei(), encoding="utf-8") as f:
         return json.load(f).get(schluessel, {})
   except (OSError, ValueError):
      return {}


def bestaetigungen_speichern(d_bericht):
   """Urteile aus einem Bericht lokal vermerken (nur „ok“ und „falsch“). Der Treiber selbst bleibt unverändert.
   store judgements locally; the driver file stays untouched."""
   p = _bestaetigt_datei()
   try:
      with open(p, encoding="utf-8") as f:
         alle = json.load(f)
   except (OSError, ValueError):
      alle = {}
   s = alle.setdefault(d_bericht["treiber"]["schluessel"], {})
   n = 0
   for x in d_bericht.get("feld", []):
      if x["urteil"] in ("ok", "falsch"):
         s[x["id"]] = dict(urteil=x["urteil"], datum=d_bericht["datum"], firmware=d_bericht["geraet"].get("firmware", ""))
         n += 1
   for x in d_bericht.get("pruefpunkt", []):
      if x.get("antwort"):
         s["pruefpunkt." + x["id"]] = dict(urteil="beantwortet", antwort=x["antwort"], datum=d_bericht["datum"],
                                           firmware=d_bericht["geraet"].get("firmware", ""))
         n += 1
   os.makedirs(os.path.dirname(p), exist_ok=True)
   with open(p + ".neu", "w", encoding="utf-8") as f:
      json.dump(alle, f, ensure_ascii=False, indent=1)
   os.replace(p + ".neu", p)
   return n


def bestaetigt_text(schluessel):
   """Kurztext, wie viele Felder dieses Treibers am Gerät bestätigt/falsch sind. / short text of confirmed/wrong fields."""
   b = bestaetigungen(schluessel)
   if not b:
      return ""
   ok = sum(1 for v in b.values() if v.get("urteil") == "ok")
   falsch = sum(1 for v in b.values() if v.get("urteil") == "falsch")
   return "am Gerät geprüft: %d Felder bestätigt%s" % (ok, (", %d falsch" % falsch) if falsch else "")
