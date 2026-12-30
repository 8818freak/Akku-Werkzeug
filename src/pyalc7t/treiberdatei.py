# -*- coding: utf-8 -*-
# Mac-App 3.1: Treiberdateien – Gerätebeschreibungen als lesbare TOML-Dateien
# Mac app 3.1: driver files – device descriptions as readable TOML files
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Eine Treiberdatei beschreibt ein Ladegerät vollständig: Erkennung (USB-IDs, Kennbuchstaben),
# Schnittstelle, Kanäle und Grenzen, Akkutypen mit erlaubten Programmen, Programme, Fähigkeiten
# (welche Funktionen der App das Gerät unterstützt) und das Byte-Layout aller Befehle.
# Die App baut daraus Oberfläche und Protokoll; der Nachbau (emulator.py) ebenso.
# Nur eine neue Protokoll-FAMILIE (anderes Rahmenformat) braucht Programmcode – dafür gibt es
# den Schlüssel „protokoll“ (Erweiterungspunkt). Neue Geräte einer bekannten Familie brauchen nur
# eine Datei.
#
# A driver file fully describes a charger: detection (USB IDs, identification letters), port,
# channels and limits, battery types with allowed programs, programs, capabilities (which app
# functions the device supports) and the byte layout of all commands. The app builds UI and
# protocol from it; so does the emulator. Only a new protocol FAMILY (different framing) needs
# program code – that is the "protokoll" key (extension point). New devices of a known family
# need only a file.
#
# Ablage / location: eingebaute Dateien in pyalc7t/treiber/*.toml, eigene in
# <Datenordner>/Treiber/*.toml (gleicher Schlüssel ersetzt die eingebaute Datei).
# built-in files in pyalc7t/treiber/*.toml, own files in <data folder>/Treiber/*.toml
# (same key replaces the built-in file).
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import glob
import re
import tomllib

from .alccore import *
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


def _de(k):
   """Mac-App 0.9.3.1: Text aus dem Katalog, deutsch (Meldungen werden deutsch weitergegeben und erst bei der
      Anzeige übersetzt). / text from the catalogue, German (messages are passed on in German, translated on display)."""
   return _T.t("c_treiberdatei." + k, "de")

FORMAT = "akku-werkzeug-treiber"
FORMATVERSION = 1

# Protokollfamilien mit Programmcode (Erweiterungspunkte) / protocol families with program code
PROTOKOLLE = {
   "alc7000": _de("prot_alc7000"),
   "elv-stx": _de("prot_elv_stx"),
   # Mac-App 3.7: ELV Akku-Lade-Meßgeräte ALM 7004/7006/7010/9010 (Doku/Protokolle_PMess4Win_ALMWIN.md)
   "elv-alm": _de("prot_elv_alm"),
   # Mac-App 0.5.0: SkyRC MC3000 über USB-HID oder Bluetooth LE (Doku/Protokoll_SkyRC_MC3000.md)
   "skyrc-mc3000": _de("prot_skyrc"),
}
# Mac-App 3.7: Stromvorgaben der ALM-Familie (Befehl I) / current modes of the ALM family
STROMMODI = {"C/20": "IC20", "C/10": "IC10", "C/5": "IC5", "C/1": "IC1", "super": "IS", "manuell": "IM"}

# App-Namen der Akkutypen und Programme / app names of battery types and programs
AKKUTYP_APP = {"nicd_nimh": AKKU_TYP_NICD_NIMH, "blei": AKKU_TYP_BLEI, "nicd": AKKU_TYP_NICD, "nimh": AKKU_TYP_NIMH,
               "liion": AKKU_TYP_LIION, "lipo": AKKU_TYP_LIPO, "lifepo4": AKKU_TYP_LIFEPO4,
               "li435": AKKU_TYP_LI435, "nizn": AKKU_TYP_NIZN, "agm": AKKU_TYP_AGM,
               # Mac-App 3.5: für künftige Geräte (kein ALC-Gerät kennt sie) / for future devices (no ALC knows them)
               "lto": AKKU_TYP_LTO,        # Lithiumtitanat, Ladeschluß 2,70–2,80 V / lithium titanate
               "naion": AKKU_TYP_NAION,    # Natrium-Ionen: Werte erst mit Herstellerblättern festlegen / sodium-ion
               # Mac-App 0.5.0: SkyRC MC3000 / SkyRC MC3000
               "eneloop": AKKU_TYP_ENELOOP, "ram": AKKU_TYP_RAM}
PROGRAMM_APP = {"laden": PROG_LADEN, "entladen": PROG_ENTLADEN, "entladen_laden": PROG_ENTLADEN_LADEN,
                "test": PROG_TEST, "zyklisch": PROG_ZYKLISCH, "auffrischen": PROG_REFRESH,
                "wartung": PROG_WARTUNG, "formieren": PROG_FORMIEREN, "lagern": PROG_LAGERN}

# bekannte Fähigkeiten (Funktionen der App) / known capabilities (app functions)
# Mac-App 3.1: Schrittarten des Prüfassistenten / step kinds of the accuracy check assistant
PRUEFARTEN = {
   "spannung": _de("art_spannung"),
   "nullstrom": _de("art_nullstrom"),
   "laden": _de("art_laden"),
   "entladen": _de("art_entladen"),
}

FAEHIGKEITEN = {
   "temperaturen": _de("fk_temperaturen"),
   "datenbank": _de("fk_datenbank"),
   "logger": _de("fk_logger"),
   "logger_auswahl": _de("fk_logger_auswahl"),
   "logger_loeschen": _de("fk_logger_loeschen"),
   "korrektur": _de("fk_korrektur"),
   "formierstrom": _de("fk_formierstrom"),
   "pause": _de("fk_pause"),
   "vollfaktor": _de("fk_vollfaktor"),
   "aktivator": "Bleiakku-Aktivator",
   "seriennummer": _de("fk_seriennummer"),
   "sicherung": _de("fk_sicherung"),
   "echtzeituhr": _de("fk_echtzeituhr"),
   "transponder": _de("fk_transponder"),
   "pruefung": _de("fk_pruefung"),
   "funktionsfreigabe": _de("fk_funktionsfreigabe"),
}

FELDARTEN = ("zahl", "text", "bits", "auswahl")
# Mac-App 3.6: Stand der Gegenprüfung je Treiber (Anzahl unabhängiger Quellen, die übereinstimmen)
# cross-check level per driver (number of independent agreeing sources)
GEGENPRUEFT = {
   "quellen-3": _de("gp_3"),
   "quellen-2": _de("gp_2"),
   "quellen-1": _de("gp_1"),
   "nein": _de("gp_nein"),
}


class TreiberdateiFehler(Exception):
   """Fehler beim Laden/Prüfen einer Treiberdatei (mit Dateiname und Stelle).
   Error while loading/checking a driver file (with file name and location)."""

   def __init__(self, datei, meldungen):
      """Datei und Meldungsliste merken, Text bauen. / stores the file and the list of messages, builds the text."""
      self.datei = datei
      self.meldungen = list(meldungen)
      super().__init__(self.text())

   def text(self):
      return _de("fehler_kopf") % os.path.basename(self.datei or "?") + "\n– " + "\n– ".join(self.meldungen)


def kanal_hoechststrom(g, unenn, laden=True):
   """Mac-App 3.6: Höchststrom eines Kanals aus seinem grenzen-Eintrag: kleinster Wert aus i_laden/i_entladen,
   Leistung ÷ Nennspannung und – falls angegeben – der Stufe i_stufen [[bis V, A], …] (nur bei bekannter Spannung).
   maximum channel current: smallest of current limit, power ÷ nominal voltage and the voltage step."""
   imax = float(g["i_laden"] if laden else g["i_entladen"])
   wmax = g.get("w_laden" if laden else "w_entladen")
   if unenn and unenn > 0:
      if wmax:
         imax = min(imax, float(wmax) / unenn)
      for bis, a in g.get("i_stufen") or []:
         if unenn <= float(bis) + 1e-9:
            imax = min(imax, float(a))
            break
   return imax


class Feld(object):
   """Ein Feld eines Befehls/einer Antwort: Name, Bytes, Skalierung, Einheit, Grenzen.
   A field of a command/reply: name, bytes, scaling, unit, limits."""

   def __init__(self, d):
      """Feld aus der TOML-Tabelle übernehmen (fehlende Angaben mit Vorgaben).
      EN: takes the field from the TOML table (missing entries get defaults)."""
      self.name = d["name"]
      self.bytes = int(d.get("bytes", 1))
      self.art = d.get("art", "zahl")
      self.titel = d.get("titel", self.name)
      self.einheit = d.get("einheit", "")
      self.teiler = float(d.get("teiler", 1))
      self.min = d.get("min")
      self.max = d.get("max")
      self.vorgabe = d.get("vorgabe")
      self.nur_neu = bool(d.get("nur_fw2", False))       # nur Firmware ≥ 2 / only firmware ≥ 2
      self.null_ist = d.get("null_ist")                    # Rohwert, für den 0 steht / raw value 0 stands for
      self.leer = d.get("leer")                            # Rohwert „nicht vorhanden“ / raw "not present"
      self.werte = {int(k): v for k, v in (d.get("werte") or {}).items()}   # auswahl
      self.bits = d.get("bits") or []                      # [{maske, titel}]
      self.hinweis = d.get("hinweis", "")
      self.schreibbar = bool(d.get("schreibbar", True))
      self.experte = bool(d.get("experte", False))

   def roh_lesen(self, b, i):
      """Rohwert ab Byte i lesen: Zahlen big-endian ohne Vorzeichen, Text latin-1; null_ist ersetzt eine 0.
      EN: reads the raw value at byte i: numbers big-endian unsigned, text latin-1; null_ist replaces a 0."""
      n = self.bytes
      if self.art == "text":
         return bytes(b[i:i + n]).decode("latin-1").rstrip("\x00 ").strip()
      v = 0
      for k in range(n):
         v = v * 256 + b[i + k]
      if self.null_ist is not None and v == 0:
         v = int(self.null_ist)
      return v

   def roh_schreiben(self, v):
      """Rohwert als Bytes (big-endian, auf den Wertebereich begrenzt; Text mit Leerzeichen aufgefüllt).
      EN: raw value as bytes (big-endian, clamped to the range of the field; text padded with spaces)."""
      n = self.bytes
      if self.art == "text":
         return str(v or "")[:n].encode("latin-1", "replace").ljust(n, b" ")
      v = int(round(v or 0))
      v = max(0, min((1 << (8 * n)) - 1, v))
      return bytes((v >> (8 * (n - 1 - k))) & 0xFF for k in range(n))

   def anzeige(self, roh):
      """Rohwert -> Anzeigewert (geteilt), None für den Leerwert. / raw value -> display value (divided), None for
      the empty value."""
      if roh is None or (self.leer is not None and roh == self.leer):
         return None
      if self.art in ("text", "bits", "auswahl"):
         return roh
      return roh / self.teiler if self.teiler != 1 else roh

   def roh(self, anzeige):
      """Anzeigewert -> Rohwert (mal Teiler, gerundet). / display value -> raw value (times the divisor, rounded)."""
      if self.art in ("text", "bits", "auswahl"):
         return anzeige
      return int(round(float(anzeige) * self.teiler))

   def pruefen(self, anzeige):
      """Fehlertext oder "" (Grenzen in Anzeige-Einheit). / error text or ""."""
      if self.art != "zahl" or anzeige is None:
         return ""
      if self.min is not None and anzeige < self.min - 1e-9:
         return _de("unter_min") % (self.titel, anzeige, self.min, self.einheit)
      if self.max is not None and anzeige > self.max + 1e-9:
         return _de("ueber_max") % (self.titel, anzeige, self.max, self.einheit)
      return ""


class Satz(object):
   """Byte-Layout einer Antwort/eines Befehls aus einer Feldliste.
   Byte layout of a reply/command from a field list."""

   def __init__(self, felder):
      self.felder = [Feld(f) for f in felder]

   def laenge(self, neu=True):
      return sum(f.bytes for f in self.felder if neu or not f.nur_neu)

   def lesen(self, b, neu=True):
      """Bytes in ein Wörterbuch Name → Rohwert zerlegen; neu=False läßt Felder neuer Firmware aus.
      EN: splits the bytes into a dict name → raw value; neu=False skips the fields of newer firmware."""
      w = {}; i = 0
      for f in self.felder:
         if f.nur_neu and not neu:
            continue
         if i + f.bytes > len(b):
            break
         w[f.name] = f.roh_lesen(b, i)
         i += f.bytes
      return w

   def schreiben(self, w, neu=True):
      """Wörterbuch Name → Rohwert in Bytes umsetzen (Gegenstück zu lesen).
      EN: turns a dict name → raw value into bytes (the counterpart of lesen)."""
      r = bytearray()
      for f in self.felder:
         if f.nur_neu and not neu:
            continue
         v = w.get(f.name)
         if v is None:
            v = f.vorgabe_roh()
         r += f.roh_schreiben(v)
      return bytes(r)

   def feld(self, name):
      """Feld nach Namen oder None. / the field with this name or None."""
      for f in self.felder:
         if f.name == name:
            return f
      return None


def _vorgabe_roh(self):
   """Vorgabewert eines Feldes als Rohwert (wird unten als Feld.vorgabe_roh eingehängt).
   EN: default value of a field as a raw value (attached below as Feld.vorgabe_roh)."""
   if self.vorgabe is None:
      return "" if self.art == "text" else 0
   return self.roh(self.vorgabe)


Feld.vorgabe_roh = _vorgabe_roh


class Beschreibung(object):
   """Geprüfte Treiberdatei mit bequemen Zugriffen. / A checked driver file with handy accessors."""

   def __init__(self, d, datei, eigen=False, herkunft=None):
      """Die geprüften Daten in Attribute übernehmen. / takes the checked data into attributes."""
      self.daten = d
      self.datei = datei
      self.eigen = eigen
      # Mac-App 3.4: Herkunft „eingebaut“ | „sammlung“ (heruntergeladen) | „eigen“; heruntergeladene Treiber
      # mit Status „ungeprüft“ sind nur zum Lesen da, Schreibbefehle erst nach Bestätigung je Gerät.
      # origin built-in | collection (downloaded) | own; unverified downloads: read only until confirmed per device.
      self.herkunft = herkunft or ("eigen" if eigen else "eingebaut")
      self.ungeprueft = False
      if self.herkunft == "sammlung":
         try:
            from . import sammlungen
            self.ungeprueft = sammlungen.status_von(datei) != "geprüft"
         except Exception:
            _plog.debug("Beschreibung.__init__: Status gilt als ungeprüft (sichere Richtung)", exc_info=True)
            self.ungeprueft = True
      if d.get("status") == "ungeprüft":
         self.ungeprueft = True        # z. B. mit dem Treiber-Assistenten erstellt / e.g. made with the assistant
      self.schluessel = d["schluessel"]
      self.name = d["name"]
      self.hersteller = d.get("hersteller", "")
      self.getestet = bool(d.get("getestet", False))
      self.quelle = d.get("quelle", "")
      self.hinweis = d.get("hinweis", "")
      self.protokoll = d["protokoll"]
      self.erkennung = d.get("erkennung", {})
      self.schnittstelle = d.get("schnittstelle", {})
      k = d.get("kanaele", {})
      self.kanaele = int(k.get("anzahl", 1))
      # Mac-App 0.8.8 (G36): "nummer" = aufgedruckte Nummer im Rahmen (ALC 8000: Index 1–3)
      # 0.8.8 (G36): "nummer" = printed number in the frame (ALC 8000: index 1–3)
      self.kanal_im_rahmen = k.get("im_rahmen", "nummer-1")     # "nummer-1" | "null" | "nummer" | "vorwahl"
      self.grenzen = {int(g["kanal"]): g for g in k.get("grenzen", [])}
      self.geteilt = {int(g["kanal"]): (int(g["mit"]), float(g.get("strom", 1.0))) for g in k.get("geteilt", [])}
      self.endstufen = {}
      for a, b in k.get("endstufen_paare", []):
         self.endstufen[int(a)] = int(b); self.endstufen[int(b)] = int(a)
      self.aktivator_kanaele = [int(x) for x in k.get("aktivator", [])]
      # Mac-App 3.6: gemeinsame Ladeleistung je Kanalgruppe / shared charging power per channel group
      self.leistung_gemeinsam = [dict(kanaele=[int(x) for x in g.get("kanaele", [])], va=float(g.get("va", 0)))
                                 for g in k.get("leistung_gemeinsam", [])]
      self.gegenprueft = d.get("gegenprueft", "")
      # Mac-App 3.8: Gegenprüfung einzelner Zusatzbefehle (Fähigkeit → quellen-n), z. B. { echtzeituhr = "quellen-2" }
      # cross-check of single extra commands (capability → quellen-n)
      self.zusatzbefehle_gegenprueft = dict(d.get("zusatzbefehle_gegenprueft") or {})
      # Mac-App 3.7: Stromvorgabe (elv-alm) und reine Vorlagen / current modes (elv-alm) and templates only
      self.strom = d.get("strom", {})
      self.nur_vorlage = bool(d.get("nur_vorlage", False))
      self.akkutypen = d.get("akkutypen", [])
      self.programme = d.get("programme", [])
      self.faehigkeiten = set(d.get("faehigkeiten", []))
      self.saetze = {n: Satz(v.get("felder", [])) for n, v in d.get("saetze", {}).items()}
      self.parameter = d.get("parameter", {})
      self.parameter_saetze = {n: Satz(v.get("felder", [])) for n, v in self.parameter.items()}
      self.varianten = d.get("varianten", {})
      self.emulator = d.get("emulator", {})
      # Mac-App 0.9.2: Firmware-Hinweis (Stände, Links; nicht in der Treiber-Prüfsumme) – Auswertung in firmware.py
      # 0.9.2: firmware notice (versions, links; not part of the driver checksum) – evaluated in firmware.py
      self.firmware = dict(d.get("firmware") or {})

   # ------------------------------------------------------------------ Abfragen / queries
   def kann(self, faehigkeit):
      return faehigkeit in self.faehigkeiten

   def leistungsgruppe(self, kanal):
      """Mac-App 3.6: dict(kanaele, va) der Gruppe mit gemeinsamer Ladeleistung, zu der kanal gehört, oder None.
      the group with shared charging power that contains kanal, or None."""
      for g in self.leistung_gemeinsam:
         if int(kanal) in g["kanaele"]:
            return g
      return None

   def befehl_bestaetigt(self, faehigkeit):
      """Mac-App 3.8: Ist der Zusatzbefehl dieser Fähigkeit durch mindestens zwei Quellen bestätigt? Sonst schreibt
      die App erst nach einer eigenen Freigabe. / confirmed by at least two sources? otherwise only after an unlock."""
      return self.zusatzbefehle_gegenprueft.get(faehigkeit, "nein") in ("quellen-2", "quellen-3")

   def gegenprueft_text(self):
      """Mac-App 3.6: Klartext zum Feld gegenprueft (leer, wenn nicht angegeben). / plain text."""
      return GEGENPRUEFT.get(self.gegenprueft, self.gegenprueft)

   def typ_nach_code(self, code):
      """Akkutyp zum Gerätecode oder None. / the battery type for a device code or None."""
      for t in self.akkutypen:
         if int(t["code"]) == code:
            return t
      return None

   def typ_nach_app(self, app_typ, chemie=""):
      """Gerätecode für einen App-Akkutyp. / device code for an app battery type."""
      if app_typ == AKKU_TYP_NICD_NIMH:
         app_typ = AKKU_TYP_NICD if "nicd" in (chemie or "").lower() else AKKU_TYP_NIMH
      for t in self.akkutypen:
         if AKKUTYP_APP.get(t["app"]) == app_typ:
            return int(t["code"])
      for t in self.akkutypen:
         if t["app"] == "nicd_nimh" and app_typ in AKKU_TYPEN_NI:
            return int(t["code"])
      # Mac-App 0.5.0: Eneloop an Geräten ohne eigenen Typ als NiMH / Eneloop as NiMH on devices without the type
      if app_typ == AKKU_TYP_ENELOOP:
         return self.typ_nach_app(AKKU_TYP_NIMH)
      return None

   def app_typen(self):
      """Akkutypen der App, die das Gerät kann (ohne Doppelte). / the app's battery types this device supports."""
      erg = []
      for t in self.akkutypen:
         a = AKKUTYP_APP[t["app"]]
         if a not in erg:
            erg.append(a)
      # NiCd/NiMH-Sammeltyp, wenn beide einzeln vorhanden / combined type if both exist
      if AKKU_TYP_NICD in erg and AKKU_TYP_NIMH in erg and AKKU_TYP_NICD_NIMH not in erg:
         erg.insert(0, AKKU_TYP_NICD_NIMH)
      if AKKU_TYP_NICD_NIMH in erg:
         for x in (AKKU_TYP_NICD, AKKU_TYP_NIMH):
            if x not in erg:
               erg.append(x)
      return erg

   def prog_nach_app(self, app_prog):
      """Geräteprogramm zum App-Programmnamen oder None. / the device program for an app program name or None."""
      for p in self.programme:
         if PROGRAMM_APP.get(p["app"]) == app_prog:
            return p
      return None

   def prog_nach_code(self, code):
      """Geräteprogramm zum Gerätecode oder None. / the device program for a device code or None."""
      for p in self.programme:
         if int(p["code"]) == code:
            return p
      return None

   def app_programme(self):
      return [PROGRAMM_APP[p["app"]] for p in self.programme]

   def erlaubte_programme(self, app_typ, chemie=""):
      """App-Programme, die das Gerät für diesen Akkutyp erlaubt. / programs allowed for this type."""
      code = self.typ_nach_app(app_typ, chemie)
      t = self.typ_nach_code(code) if code is not None else None
      if not t or "programme" not in t:
         return self.app_programme()
      return [PROGRAMM_APP[x] for x in t["programme"] if x in PROGRAMM_APP]

   def variante(self, buchstabe):
      return self.varianten.get(buchstabe)

   def schnittstelle_text(self):
      """Schnittstelle als lesbarer Text (z. B. „seriell, 9600 Bd 8N1“). / the port as readable text."""
      s = self.schnittstelle
      t = s.get("art", "seriell")
      if self.protokoll == "skyrc-mc3000":
         return _de("usb_ble") % ", ".join(self.erkennung.get("usb", []))
      return "%s, %s Bd %s%s%s" % (t, s.get("baud", 9600), s.get("datenbits", 8), s.get("paritaet", "N"), s.get("stopbits", 1))


# ---------------------------------------------------------------------------- Prüfen / validation
def _fw_tupel(text):
   """Firmwarestand als Zahlenpaar: „1.25“ → (1, 25); ungültig → (0, 0).
   EN: firmware version as a pair of numbers: "1.25" → (1, 25); invalid → (0, 0)."""
   try:
      a, b = str(text or "").strip().lstrip("Vv").split(".")[:2]
      return int(a), int(b)
   except (TypeError, ValueError):
      return (0, 0)


def pruefen(d, datei=""):
   """Prüft eine Treiberdatei; liefert eine Liste von Fehlermeldungen (leer = in Ordnung).
   EN: checks a driver file; returns a list of errors (empty = fine)."""
   f = []
   if d.get("format") != FORMAT:
      f.append(_de("p_format") % FORMAT)
   if int(d.get("formatversion", 0) or 0) > FORMATVERSION:
      f.append(_de("p_formatversion") % (d.get("formatversion"), FORMATVERSION))
   for k in ("schluessel", "name", "protokoll"):
      if not isinstance(d.get(k), str) or not d.get(k):
         f.append(_de("p_pflicht") % k)
   if d.get("protokoll") and d["protokoll"] not in PROTOKOLLE:
      f.append(_de("p_protokoll") % (d["protokoll"], ", ".join(PROTOKOLLE)))
   k = d.get("kanaele", {})
   try:
      n = int(k.get("anzahl", 0))
      if not 1 <= n <= 8:
         f.append(_de("p_anzahl"))
   except (TypeError, ValueError):
      f.append(_de("p_anzahl_zahl")); n = 0
   for g in k.get("grenzen", []):
      if not 1 <= int(g.get("kanal", 0)) <= max(n, 1):
         f.append(_de("p_grenzen_kanal") % g.get("kanal"))
      for x in ("i_laden", "i_entladen"):
         if not isinstance(g.get(x), (int, float)) or g[x] <= 0:
            f.append(_de("p_grenzen_wert") % (g.get("kanal"), x))
   for g in k.get("grenzen", []):
      st = g.get("i_stufen")
      if st is not None:
         if not isinstance(st, list) or not st or not all(isinstance(x, list) and len(x) == 2 and
                                                         all(isinstance(y, (int, float)) and y > 0 for y in x) for x in st):
            f.append(_de("p_stufen_liste") % g.get("kanal"))
         elif [x[0] for x in st] != sorted(x[0] for x in st):
            f.append(_de("p_stufen_ordnen") % g.get("kanal"))
   # Mac-App 3.6: gemeinsame Ladeleistung, Gegenprüfung / shared charging power, cross-check level
   for g in k.get("leistung_gemeinsam", []):
      kl = g.get("kanaele") if isinstance(g, dict) else None
      if not isinstance(kl, list) or len(kl) < 2:
         f.append(_de("p_lg_liste"))
      else:
         for x in kl:
            if not isinstance(x, int) or not 1 <= x <= max(n, 1):
               f.append(_de("p_lg_kanal") % x)
      if not isinstance(g.get("va") if isinstance(g, dict) else None, (int, float)) or g["va"] <= 0:
         f.append(_de("p_lg_va"))
   if k.get("im_rahmen", "nummer-1") not in ("nummer-1", "null", "nummer", "vorwahl"):
      f.append(_de("p_im_rahmen"))
   # Mac-App 3.9: Prüfpunkte für den Treibertestmodus / check points for the driver test mode
   pp = d.get("pruefpunkte", [])
   if not isinstance(pp, list):
      f.append(_de("p_pp_liste"))
   else:
      ids = set()
      for i, p in enumerate(pp):
         if not isinstance(p, dict) or not str(p.get("id", "")).strip() or not str(p.get("frage", "")).strip():
            f.append(_de("p_pp_pflicht") % i)
            continue
         if p["id"] in ids:
            f.append(_de("p_pp_doppelt") % p["id"])
         ids.add(p["id"])
   zg = d.get("zusatzbefehle_gegenprueft", {})
   if not isinstance(zg, dict):
      f.append(_de("p_zg_tabelle"))
   else:
      for k, w in zg.items():
         if k not in FAEHIGKEITEN:
            f.append(_de("p_zg_faehigkeit") % k)
         if w not in GEGENPRUEFT:
            f.append(_de("p_zg_wert") % (k, w, ", ".join(GEGENPRUEFT)))
   # Mac-App 0.9.2: Abschnitt [firmware] (Firmware-Hinweis) grob prüfen / rough check of the [firmware] section
   fwd = d.get("firmware")
   if fwd is not None:
      if not isinstance(fwd, dict):
         f.append(_de("p_fw_tabelle"))
      else:
         for i, x in enumerate(fwd.get("fassungen") or []):
            if not isinstance(x, dict) or not str(x.get("fassung", "")).strip():
               f.append(_de("p_fw_fassung") % i)
         for k in ("bezug", "werkzeug", "anleitung"):
            lk = fwd.get(k)
            if lk is not None and not isinstance(lk, dict):
               f.append(_de("p_fw_teil") % k)
            elif lk:
               for u in ("url", "archiv"):
                  if lk.get(u) and not str(lk[u]).startswith("https://"):
                     f.append(_de("p_fw_https") % (k, u))
               if lk.get("quelle_art", "archiv") not in ("archiv", "hersteller", "haendler", "keine"):
                  f.append(_de("p_fw_quelle") % k)
   if "gegenprueft" in d and d["gegenprueft"] not in GEGENPRUEFT:
      f.append(_de("p_gp") % (d["gegenprueft"], ", ".join(GEGENPRUEFT)))
   codes = set()
   for t in d.get("akkutypen", []):
      if t.get("app") not in AKKUTYP_APP:
         f.append(_de("p_typ_app") % (t.get("name"), t.get("app"), ", ".join(AKKUTYP_APP)))
      if "code" not in t:
         f.append(_de("p_typ_code") % t.get("name"))
      elif t["code"] in codes:
         f.append(_de("p_typ_doppelt") % t["code"])
      codes.add(t.get("code"))
      for x in ("lade_c_max", "entlade_c_max", "entlade_c_max_vor_2_08"):
         if x in t and (not isinstance(t[x], (int, float)) or t[x] <= 0):
            f.append(_de("p_typ_feld_zahl") % (t.get("name"), x))
      for p in t.get("programme", []):
         if p not in PROGRAMM_APP:
            f.append(_de("p_typ_programm") % (t.get("name"), p))
   if not d.get("akkutypen"):
      f.append(_de("p_keine_typen"))
   for p in d.get("programme", []):
      if p.get("app") not in PROGRAMM_APP:
         f.append(_de("p_prog_app") % (p.get("name"), p.get("app"), ", ".join(PROGRAMM_APP)))
      if "code" not in p:
         f.append(_de("p_prog_code") % p.get("name"))
   if not d.get("programme"):
      f.append(_de("p_keine_programme"))
   for x in d.get("faehigkeiten", []):
      if x not in FAEHIGKEITEN:
         f.append(_de("p_faehigkeit") % (x, ", ".join(FAEHIGKEITEN)))

   def felder_pruefen(wo, felder):
      """Feldliste eines Befehls prüfen (Namen eindeutig, Art/Bytes gültig). / checks the field list of a command."""
      namen = set()
      for fd in felder:
         nm = fd.get("name")
         if not nm:
            f.append(_de("p_feld_name") % wo); continue
         if nm in namen:
            f.append(_de("p_feld_doppelt") % (wo, nm))
         namen.add(nm)
         art = fd.get("art", "zahl")
         if art not in FELDARTEN:
            f.append(_de("p_feld_art") % (wo, nm, art))
         b = fd.get("bytes", 1)
         if art != "text" and b not in (1, 2, 4):
            f.append(_de("p_feld_bytes") % (wo, nm))
         if art == "text" and not (isinstance(b, int) and 1 <= b <= 64):
            f.append(_de("p_feld_text") % (wo, nm))
         if fd.get("teiler", 1) in (0, 0.0):
            f.append(_de("p_feld_teiler") % (wo, nm))
   for name, s in d.get("saetze", {}).items():
      felder_pruefen("saetze.%s" % name, s.get("felder", []))
   for name, s in d.get("parameter", {}).items():
      if not s.get("lesen"):
         f.append(_de("p_param_lesen") % name)
      felder_pruefen("parameter.%s" % name, s.get("felder", []))
   if d.get("protokoll") == "elv-stx":
      for pflicht in ("kanal", "datenbank"):
         if pflicht == "datenbank" and "datenbank" not in d.get("faehigkeiten", []):
            continue
         if pflicht not in d.get("saetze", {}):
            f.append(_de("p_stx_satz") % pflicht)
      if not d.get("varianten"):
         f.append(_de("p_stx_varianten"))
   # Mac-App 3.7: Familie elv-alm – Codes sind ASCII-Werte der Befehlsbuchstaben, Varianten = Antwort auf „v“
   # elv-alm family: codes are ASCII values of the command letters, variants = reply to "v"
   if d.get("protokoll") == "elv-alm":
      for wo, liste in ((_de("wo_akkutyp"), d.get("akkutypen", [])), (_de("wo_programm"), d.get("programme", []))):
         for t in liste:
            c = t.get("code")
            if not isinstance(c, int) or not 33 <= c <= 126:
               f.append(_de("p_alm_code") % (wo, t.get("name")))
            elif "zeichen" in t and t["zeichen"] != chr(c):
               f.append(_de("p_alm_zeichen") % (wo, t.get("name"), t["zeichen"], c, chr(c)))
      for t in d.get("akkutypen", []):
         if not isinstance(t.get("stufe_v", 1.2), (int, float)) or t.get("stufe_v", 1.2) <= 0:
            f.append(_de("p_typ_stufe_v_zahl") % t.get("name"))
         if not isinstance(t.get("u_nenn"), (int, float)) or t["u_nenn"] <= 0:
            f.append(_de("p_alm_unenn") % t.get("name"))
      if not d.get("varianten"):
         f.append(_de("p_alm_varianten"))
      st = d.get("strom", {})
      for m in st.get("modi", []):
         if m not in STROMMODI:
            f.append(_de("p_alm_modus") % (m, ", ".join(STROMMODI)))
      if not st.get("modi"):
         f.append(_de("p_alm_modi"))
      if str(d.get("schnittstelle", {}).get("paritaet", "O")) not in ("N", "E", "O"):
         f.append(_de("p_alm_paritaet"))
   # Mac-App 0.5.0: Familie skyrc-mc3000 – Betriebsart je Akkutyp, USB-Kennung, BLE-Dienst
   # skyrc-mc3000 family: operating mode per battery type, USB id, BLE service
   if d.get("protokoll") == "skyrc-mc3000":
      for t in d.get("akkutypen", []):
         ba = t.get("betriebsarten")
         if not isinstance(ba, dict) or not ba:
            f.append(_de("p_mc_ba") % t.get("name"))
            continue
         for p, c in ba.items():
            if p not in PROGRAMM_APP:
               f.append(_de("p_mc_ba_prog") % (t.get("name"), p))
            if not isinstance(c, int) or not 0 <= c <= 4:
               f.append(_de("p_mc_ba_code") % (t.get("name"), p))
         # Mac-App 0.8.8 (S17): Code 9 = Na-Ion nur mit ab_firmware 1.25 oder neuer (Firmware statisch belegt)
         # 0.8.8 (S17): code 9 = sodium-ion only with ab_firmware 1.25 or later
         if not isinstance(t.get("code"), int) or not 0 <= t["code"] <= 9:
            f.append(_de("p_mc_code") % t.get("name"))
         elif t["code"] == 9 and _fw_tupel(t.get("ab_firmware")) < (1, 25):
            f.append(_de("p_mc_naion") % t.get("name"))
         if int(t.get("zellen_max", 1)) != 1:
            f.append(_de("p_mc_zellen") % t.get("name"))
      for u in d.get("erkennung", {}).get("usb", []):
         if not re.match(r"^[0-9A-Fa-f]{4}:[0-9A-Fa-f]{4}$", str(u)):
            f.append(_de("p_mc_usb") % u)
      for z in d.get("zustaende", {}):
         if not str(z).isdigit():
            f.append(_de("p_mc_zustand") % z)
   # Mac-App 3.1: Prüfassistent „Genauigkeit prüfen“ / accuracy check assistant
   anz = int(d.get("kanaele", {}).get("anzahl", 0) or 0)
   for n, st in enumerate(d.get("pruefung", {}).get("schritte", []), 1):
      wo = _de("p_schritt") % n
      if st.get("art") not in PRUEFARTEN:
         f.append(_de("p_schritt_art") % (wo, st.get("art"), ", ".join(PRUEFARTEN)))
      if not st.get("titel"):
         f.append(_de("p_schritt_titel") % wo)
      if not isinstance(st.get("toleranz"), (int, float)) or st.get("toleranz") <= 0:
         f.append(_de("p_toleranz_zahl") % wo)
      for k in st.get("kanaele", []):
         if not (1 <= int(k) <= anz):
            f.append(_de("p_schritt_kanal") % (wo, k))
      if st.get("art") in ("laden", "entladen"):
         for k in ("strom_min", "strom_max"):
            if not isinstance(st.get(k), (int, float)):
               f.append(_de("p_schritt_strom") % (wo, k))
   return f


def _roh_lesen(datei):
   """TOML-Datei lesen; Fehler werden zu TreiberdateiFehler. / reads a TOML file; errors become TreiberdateiFehler."""
   try:
      with open(datei, "rb") as fh:
         return tomllib.load(fh)
   except tomllib.TOMLDecodeError as e:
      raise TreiberdateiFehler(datei, [_de("schreibfehler") % e])
   except OSError as e:
      raise TreiberdateiFehler(datei, [_de("nicht_lesbar") % e])


def zusammenfuehren(basis, kind):
   """Mac-App 3.2: Vererbung „basiert_auf“. Tabellen werden Schlüssel für Schlüssel zusammengeführt,
   alles andere (Zahlen, Texte, Listen, Tabellenlisten wie [[akkutypen]]) ersetzt die Datei vollständig.
   inheritance: tables are merged key by key, everything else (incl. arrays of tables) is replaced."""
   erg = dict(basis)
   for k, v in kind.items():
      if isinstance(v, dict) and isinstance(erg.get(k), dict):
         erg[k] = zusammenfuehren(erg[k], v)
      elif k == "akkutypen" and kind.get("akkutypen_ergaenzen") and isinstance(erg.get(k), list) and isinstance(v, list):
         # Mac-App 3.7: akkutypen_ergaenzen = true – Akkutypen der Basis behalten, gleiche code ersetzen,
         # neue anhängen (statt die Liste vollständig zu ersetzen).
         # keep the base's battery types, replace same code, append new ones (instead of replacing the list)
         neu = {t.get("code"): t for t in v}
         liste = [neu.pop(t.get("code")) if t.get("code") in neu else t for t in erg[k]]
         erg[k] = liste + [t for t in v if t.get("code") in neu]
      else:
         erg[k] = v
   erg.pop("basiert_auf", None)
   erg.pop("akkutypen_ergaenzen", None)
   if "nur_vorlage" not in kind:
      erg.pop("nur_vorlage", None)      # Vorlage-Eigenschaft wird nicht vererbt / not inherited
   return erg


def _aufloesen(d, datei, roh, kette=()):
   """basiert_auf rekursiv auflösen (roh: schluessel → (datei, dict)). / resolve basiert_auf recursively."""
   basis = d.get("basiert_auf")
   if not basis:
      return d
   if basis in kette or basis == d.get("schluessel"):
      raise TreiberdateiFehler(datei, [_de("kreis") % (basis, " → ".join(kette + (basis,)))])
   if basis not in roh:
      raise TreiberdateiFehler(datei, [_de("keine_basis") % basis])
   bdatei, bd = roh[basis]
   return zusammenfuehren(_aufloesen(bd, bdatei, roh, kette + (d.get("schluessel", "?"),)), d)


def laden(datei, eigen=False, roh=None, herkunft=None):
   """Eine Treiberdatei laden und prüfen. roh: bekannte Dateien für basiert_auf (sonst eingebaute + eigene).
   Load and check one driver file. roh: known files for basiert_auf (default: built-in + own)."""
   d = _roh_lesen(datei)
   basis = d.get("basiert_auf")
   if basis:
      if roh is None:
         roh = _alle_roh()[0]
      d = _aufloesen(d, datei, roh)
      d["basis"] = basis               # zur Anzeige / for display
   fehler = pruefen(d, datei)
   if fehler:
      raise TreiberdateiFehler(datei, fehler)
   return Beschreibung(d, datei, eigen, herkunft)


ENDUNG = ".ladetreiber"                 # Mac-App 3.4: eigene Endung (Inhalt TOML) / own extension (content TOML)
ENDUNGEN = (ENDUNG, ".toml")            # ältere .toml weiter lesbar / older .toml still readable


def dateien_in(ordner):
   """Treiberdateien eines Ordners (.ladetreiber und ältere .toml). / driver files in a folder."""
   erg = []
   for e in ENDUNGEN:
      erg += glob.glob(os.path.join(ordner, "*" + e))
   return sorted(erg)


def ordner_liste():
   """(Ordner, eigen, Herkunft) in Ladereihenfolge: eingebaut < Sammlung < eigene; die spätere gewinnt.
   EN: (folder, own, origin) in load order: built-in < collection < own; the later one wins."""
   from . import sammlungen
   return ((eingebaut_ordner(), False, "eingebaut"), (sammlungen.ordner(_T.kennung("Ladetreiber")), False, "sammlung"),
           (eigener_ordner(), True, "eigen"))


def _alle_roh():
   """schluessel → (datei, dict) aller lesbaren Dateien (eigene ersetzen eingebaute) und Lesefehler.
   key → (file, dict) of all readable files (own replace built-in) plus read errors."""
   roh = {}; fehler = []; liste = []
   for ordner, eigen, herkunft in ordner_liste():
      for datei in dateien_in(ordner):
         try:
            d = _roh_lesen(datei)
         except TreiberdateiFehler as e:
            fehler.append(e); continue
         schl = d.get("schluessel") or os.path.basename(datei)
         roh[schl] = (datei, d)
         liste.append((datei, eigen, schl, herkunft))
   return roh, fehler, liste


def eingebaut_ordner():
   return os.path.join(os.path.dirname(os.path.abspath(__file__)), "treiber")


def eigener_ordner():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Treiber")


_CACHE = [None, []]


def alle(neu_laden=False):
   """Alle Beschreibungen (eingebaute + eigene; eigene ersetzen gleiche Schlüssel) und die Fehlerliste.
   All descriptions (built-in + own; own replace same keys) and the list of errors."""
   if _CACHE[0] is not None and not neu_laden:
      return _CACHE[0], _CACHE[1]
   erg = {}; reihe = []
   roh, fehler, liste = _alle_roh()
   for datei, eigen, schl, herkunft in liste:
      if roh[schl][0] != datei:
         continue                      # von einer eigenen Datei ersetzt / replaced by an own file
      try:
         b = laden(datei, eigen, roh, herkunft)
      except TreiberdateiFehler as e:
         fehler.append(e); continue
      if b.schluessel not in erg:
         reihe.append(b.schluessel)
      erg[b.schluessel] = b
   alt = list(reihe)
   reihe.sort(key=lambda k: (int(erg[k].daten.get("reihenfolge", 100)), alt.index(k)))
   _CACHE[0] = [erg[k] for k in reihe]
   _CACHE[1] = fehler
   return _CACHE[0], fehler


def beschreibung(schluessel):
   """Geladene Beschreibung zum Schlüssel oder None. / the loaded description for a key or None."""
   for b in alle()[0]:
      if b.schluessel == schluessel:
         return b
   return None


# ---------------------------------------------------------------------------- Mac-App 3.4: Export
def export_text(b, aufloesen=False):
   """Treiber als .ladetreiber-Text. aufloesen=False: Originaldatei mit basiert_auf unverändert;
   True: basiert_auf aufgelöst, eigenständige Datei. / driver as .ladetreiber text: original (keeps
   basiert_auf) or resolved stand-alone file."""
   if not aufloesen or not b.daten.get("basis"):
      with open(b.datei, encoding="utf-8") as fh:
         return fh.read()
   from . import tomlschreiber
   d = dict(b.daten)
   basis = d.pop("basis", None)
   kopf = [_de("export_kopf") % b.name,
           _de("export_eigen") % basis,
           _T.t("c_treiberdatei.export_eigen_en", "en")]
   return tomlschreiber.dumps(d, kopf)


def exportieren(b, ziel, aufloesen=False):
   """Beschreibung als TOML-Datei schreiben (vorher selbst geprüft); aufloesen: Vererbung ausschreiben.
   EN: writes a description as a TOML file (checked before); aufloesen: writes out the inheritance."""
   text = export_text(b, aufloesen)
   tomllib.loads(text)                 # Selbstprüfung / self check
   if not ziel.lower().endswith(ENDUNG):
      ziel += ENDUNG
   with open(ziel, "w", encoding="utf-8") as fh:
      fh.write(text)
   return ziel


def vorschau(pfad):
   """Datei prüfen, ohne sie zu übernehmen: (Beschreibung | None, Fehlertext | "").
   EN: checks a file without installing it: (description | None, error text | "")."""
   try:
      return laden(pfad, True), ""
   except TreiberdateiFehler as e:
      return None, e.text()


def uebernehmen(pfad):
   """Treiberdatei in den eigenen Ordner kopieren (als .ladetreiber). / copy into own folder."""
   import shutil
   os.makedirs(eigener_ordner(), exist_ok=True)
   name = os.path.splitext(os.path.basename(pfad))[0] + ENDUNG
   ziel = os.path.join(eigener_ordner(), name)
   if os.path.abspath(pfad) != os.path.abspath(ziel):
      shutil.copyfile(pfad, ziel)
   alle(True)
   return ziel


def nach_usb(vid_pid):
   """Beschreibungen, deren USB-Kennung paßt („0403:F06E“). / the descriptions that match a USB id."""
   v = vid_pid.upper()
   return [b for b in alle()[0] if v in [x.upper() for x in b.erkennung.get("usb", [])]]
