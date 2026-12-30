# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Import der ChargeProfessional-Akkudatenbank „accu.alc“ (ELV ChargeProfessional, Java) in die
# Akkutypen (Tabelle vorlagen) und Akkus (Tabelle akkus) – Leser, Vorschau mit Doppelprüfung, Übernahme.
# Mac app 0.8.9: import of the ChargeProfessional battery database "accu.alc" (ELV ChargeProfessional, Java) into
# battery types (table vorlagen) and batteries (table akkus) – reader, preview with duplicate check, import.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Dateiformat / file format (geprüft an ChargeProfessional 3.0.1, Klasse Communication.AccuStatic, mit einer von
# der echten Klasse per ObjectOutputStream geschriebenen Datei / verified against ChargeProfessional 3.0.1 with a
# file written by the real class through ObjectOutputStream):
#   Java-Serialisierung: TC_ARRAY "[LCommunication.AccuStatic;" mit 40 Elementen, je TC_OBJECT
#   "Communication.AccuStatic", serialVersionUID 1, Flags SC_SERIALIZABLE, keine eigene writeObject-Methode.
#   Java serialisation: TC_ARRAY of 40 TC_OBJECT elements, serialVersionUID 1, no custom writeObject.
#   Feldreihenfolge im Strom (NICHT die Deklarationsreihenfolge – Java sortiert: erst primitive Felder nach Namen,
#   dann Objektfelder nach Namen) / field order in the stream (primitives sorted by name, then object fields):
#     alcNr I, breakLoadUnload I, capacity I, cells I, chargeCurrent I, dischargeCurrent I, flags I,
#     internalNr I, loadFactor I, type I, update Z, name L(java.lang.String)
#   Der Leser liest die Reihenfolge aus der Klassenbeschreibung der Datei und hängt nicht von ihr ab.
#   The reader takes the order from the class description in the file and does not depend on it.
#   Einheiten / units: capacity 0,0001 mAh, chargeCurrent/dischargeCurrent 0,1 mA, breakLoadUnload min,
#   type 255 = Platz nicht verwendet / slot unused, flags Bit 0 = Aktivator (nur Pb),
#   loadFactor in % der Nennkapazität, 250 = Ladefaktor-Abschaltung aus / 250 = load-factor cut-off off.
#
# Sicherheit / safety: eigener kleiner Leser – es wird KEIN Java-Code und kein pickle ausgeführt; nur die oben
# genannten Klassen und Elemente werden angenommen, alles andere ergibt eine klare Fehlermeldung.
# Own small reader – NO Java code, no pickle is executed; only the classes above are accepted, everything else
# gives a clear error message.
#
# Reines Python-Modul ohne Qt; akkudb (lädt Qt) und sicherung werden erst beim Übernehmen geladen.
# Pure Python module without Qt; akkudb (loads Qt) and sicherung are loaded only when importing.
import math
import os
import struct
from dataclasses import dataclass, field
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

# --------------------------------------------------------------------------- Texte / texts
# Mac-App 0.8.9: alle sichtbaren Texte an einer Stelle (für eine spätere Übersetzung).
# all visible texts in one place (for a later translation).
TEXTE = {
   "fehler_gross": T.KText("c_cp_akkudb.datei_gross_chargeprofessional_akkudaten"),
   "fehler_leer": T.KText("c_cp_akkudb.datei_leer"),
   "fehler_magie": T.KText("c_cp_akkudb.keine_chargeprofessional_akkudatenbank_k"),
   "fehler_ende": T.KText("c_cp_akkudb.datei_endet_mitten_daten"),
   "fehler_element": T.KText("c_cp_akkudb.unerwartetes_element_x_x"),
   "fehler_klasse": T.KText("c_cp_akkudb.unerwartete_klasse_erwartet_communicatio"),
   "fehler_flags": T.KText("c_cp_akkudb.klasse_unterstuetzter_serialisierung_fla"),
   "fehler_verweis": T.KText("c_cp_akkudb.ungueltiger_rueckverweis_datei_beschaedi"),
   "fehler_feldtyp": T.KText("c_cp_akkudb.unbekannter_feldtyp_klassenbeschreibung"),
   "fehler_feld_fehlt": T.KText("c_cp_akkudb.pflichtfeld_fehlt_klassenbeschreibung"),
   "fehler_anzahl": T.KText("c_cp_akkudb.unplausible_anzahl_plaetze"),
   "fehler_text": T.KText("c_cp_akkudb.textfeld_lang_beschaedigt"),
   "fehler_kein_feld": T.KText("c_cp_akkudb.feld_hat_unerwarteten_inhalt"),
   "fehler_tiefe": T.KText("c_cp_akkudb.klassenbeschreibung_tief_verschachtelt"),
   "fehler_oeffnen": T.KText("c_cp_akkudb.datei_laesst_sich_lesen"),
   "hinweis_suid": T.KText("c_cp_akkudb.serialversionuid_statt_andere_chargeprof"),
   "hinweis_rest": T.KText("c_cp_akkudb.nach_daten_folgen_byte"),
   "hinweis_anzahl": T.KText("c_cp_akkudb.datei_enthaelt_plaetze_statt"),
   "typ_unbekannt": T.KText("c_cp_akkudb.unbekannt"),
   "leer": T.KText("c_cp_akkudb.verwendet"),
   "platzname": "CP-Platz %d",
   "status_neu": "neu",
   "status_vorhanden": T.KText("c_cp_akkudb.schon_vorhanden_ueberspringen"),
   "status_umbenannt": T.KText("c_cp_akkudb.name_schon_vergeben_als"),
   "status_doppelt": T.KText("c_cp_akkudb.doppelt_datei_ueberspringen"),
   "status_leer": T.KText("c_cp_akkudb.verwendet"),
   "status_ungueltig": T.KText("c_cp_akkudb.uebernehmbar"),
   "akku_vorhanden": T.KText("c_cp_akkudb.akku_dieser_bezeichnung_vorhanden"),
   "aehnlich": T.KText("c_cp_akkudb.gleiche_werte_wie_akkutyp"),
   "h_typ_unbekannt": T.KText("c_cp_akkudb.akkutyp_code_unbekannt"),
   "h_kap_klein": T.KText("c_cp_akkudb.kapazitaet_unter_mah"),
   "h_kap_gross": T.KText("c_cp_akkudb.kapazitaet_ueber_ah"),
   "h_zellen_null": T.KText("c_cp_akkudb.zellenzahl_wie_chargeprofessional_als"),
   "h_zellen_gross": T.KText("c_cp_akkudb.zellenzahl_ausserhalb"),
   "h_strom_fehlt": T.KText("c_cp_akkudb.fehlt_datei_vorsichtige_vorgabe"),
   "h_strom_cp": T.KText("c_cp_akkudb.ueber_chargeprofessional_grenze_begrenzt"),
   "h_strom_2c": T.KText("c_cp_akkudb.ueber_c_c_begrenzt"),
   "h_aktivator_nicht_pb": T.KText("c_cp_akkudb.aktivator_gesetzt_obwohl_kein"),
   "ladestrom": T.KText("c_cp_akkudb.ladestrom"),
   "entladestrom": T.KText("c_cp_akkudb.entladestrom"),
   "notiz": T.KText("c_cp_akkudb.uebernommen_aus_chargeprofessional_akkud"),
   "notiz_pause": T.KText("c_cp_akkudb.pause_laden_entladen_min"),
   "notiz_faktor": T.KText("c_cp_akkudb.ladefaktor_abschaltung_nennkapazitaet"),
   "notiz_faktor_aus": T.KText("c_cp_akkudb.ladefaktor_abschaltung_aus"),
   "notiz_aktivator": T.KText("c_cp_akkudb.aktivator"),
   "herkunft": T.KText("c_cp_akkudb.chargeprofessional_akkudatenbank_platz"),
   "wer": "ChargeProfessional-Import",
   "sicherung_fehler": T.KText("c_cp_akkudb.sicherung_vor_import_fehlgeschlagen"),
   "fehler_zeile": T.KText("c_cp_akkudb.platz"),
}

# Aktionen je Zeile / actions per row
AKTION_NICHTS = "nichts"       # überspringen / skip
AKTION_TYP = "typ"             # als Akkutyp / as battery type
AKTION_TYP_AKKU = "typ_akku"   # als Akkutyp + Akku / as battery type + battery
AKTIONEN = ((AKTION_TYP, T.KText("c_cp_akkudb.als_typ")), (AKTION_TYP_AKKU, T.KText("c_cp_akkudb.als_typ_akku")),
            (AKTION_NICHTS, T.KText("c_cp_akkudb.ueberspringen")))

# Zeilenzustand / row state
ST_NEU, ST_VORHANDEN, ST_UMBENANNT, ST_DOPPELT, ST_LEER, ST_UNGUELTIG = (
   "neu", "vorhanden", "umbenannt", "doppelt", "leer", "ungueltig")

# ChargeProfessional-Typcodes → (Anzeigename, App-Akkutyp, Zellchemie-Text). App-Codes wie alccore.AKKU_TYP_*.
# ChargeProfessional type codes → (display name, app battery type, cell chemistry text).
CP_TYPEN = {
   0: ("NiCd", 2, "NiCd"),                     # AKKU_TYP_NICD
   1: ("NiMH", 3, "NiMH"),                     # AKKU_TYP_NIMH
   2: ("Li-4.1", 4, "Li-Ion"),                 # AKKU_TYP_LIION (4,10 V)
   3: ("Li-4.2", 5, "Li-Ion"),                 # AKKU_TYP_LIPO (4,20 V)
   4: ("Pb", 1, ""),                           # AKKU_TYP_BLEI (Technik unbekannt / technology unknown)
   5: ("LiFePO4", 6, "LiFePO4"),               # AKKU_TYP_LIFEPO4
   6: ("Li-4.35", 7, ""),                      # AKKU_TYP_LI435
   7: ("NiZn", 8, ""),                         # AKKU_TYP_NIZN
   8: ("AGM/CA", 9, ""),                       # AKKU_TYP_AGM (AGM oder Calcium / AGM or calcium)
}
CP_LEER = 255
CP_PB = 4
CP_LADEFAKTOR_AUS = 250
CP_STROM_MAX_A = 5.0           # Grenze des ChargeProfessional-Formulars / limit of the CP form
MAX_GROESSE = 1024 * 1024      # Sicherheitsgrenze / safety limit (eine echte Datei hat ca. 2,4 KB)
MAX_PLAETZE = 1000
MAX_TEXT = 4096

_KLASSE = "Communication.AccuStatic"
_FELD = object()   # Platzhalter-Handle für das Feld selbst / placeholder handle for the array itself
_ARRAYKLASSE = T.kennung("[LCommunication.AccuStatic;")
_PFLICHT = ("name", "type", "cells", "capacity", "chargeCurrent", "dischargeCurrent")
_PRIM = {"B": ">b", "C": ">H", "D": ">d", "F": ">f", "I": ">i", "J": ">q", "S": ">h", "Z": ">?"}

# Java-Serialisierung / Java serialisation
_MAGIE = b"\xac\xed\x00\x05"
TC_NULL, TC_REFERENCE, TC_CLASSDESC, TC_OBJECT, TC_STRING, TC_ARRAY = 0x70, 0x71, 0x72, 0x73, 0x74, 0x75
TC_ENDBLOCKDATA, TC_LONGSTRING = 0x78, 0x7C
_HANDLE_BASIS = 0x7E0000
SC_WRITE_METHOD, SC_SERIALIZABLE, SC_EXTERNALIZABLE = 0x01, 0x02, 0x04


class CPFehler(ValueError):
   """Datei ist keine (lesbare) ChargeProfessional-Akkudatenbank / file is not a (readable) CP battery database."""


@dataclass
class CPEintrag:
   """Ein Platz der ChargeProfessional-Akkudatenbank / one slot of the CP battery database."""
   platz: int                 # 1-basiert wie in ChargeProfessional („Nr. n“) / 1-based as in CP
   name: str = ""
   cp_typ: int = CP_LEER
   zellen: int = 0
   kap_mah: float = 0.0
   lad_ma: float = 0.0
   entl_ma: float = 0.0
   pause_min: int = 0
   flags: int = 0
   ladefaktor: int = CP_LADEFAKTOR_AUS
   leer: bool = True
   roh: dict = field(default_factory=dict)

   @property
   def aktivator(self):
      return bool(self.flags & 1)

   @property
   def typname(self):
      t = CP_TYPEN.get(self.cp_typ)
      return t[0] if t else (TEXTE["leer"] if self.cp_typ == CP_LEER else TEXTE["typ_unbekannt"] % self.cp_typ)

   @property
   def akkutyp(self):
      t = CP_TYPEN.get(self.cp_typ)
      return t[1] if t else None

   @property
   def ladefaktor_aktiv(self):
      # 250 = abgeschaltet (PanelLadefaktor); 0 kommt in echten Dateien nicht vor und gilt ebenfalls als aus
      # 250 = switched off; 0 does not occur in real files and counts as off as well
      return 0 < self.ladefaktor < CP_LADEFAKTOR_AUS

   @property
   def ladefaktor_text(self):
      return "%d %%" % self.ladefaktor if self.ladefaktor_aktiv else "aus"


@dataclass
class CPDatenbank:
   """Inhalt einer ChargeProfessional-Akkudatenbank (accu.alc): Einträge und Lesehinweise.
   contents of a ChargeProfessional battery database (accu.alc): entries and reading hints."""
   pfad: str = ""
   eintraege: list = field(default_factory=list)
   hinweise: list = field(default_factory=list)

   def belegte(self):
      return [e for e in self.eintraege if not e.leer]


# --------------------------------------------------------------------------- Leser / reader
class _Leser:
   """Minimaler Java-Serialisierungsleser nur für AccuStatic[] / minimal reader for AccuStatic[] only."""

   def __init__(self, daten):
      """Leser über die Rohbytes; p = Leseposition, handles = Java-Rückverweistabelle.
      reader over the raw bytes; p = read position, handles = Java back-reference table."""
      self.d = daten
      self.p = 0
      self.handles = []
      self.hinweise = []

   def _n(self, n):
      """Die nächsten n Bytes; über das Dateiende hinaus gibt es einen Fehler statt Absturz.
      the next n bytes; reading past the end raises an error instead of crashing."""
      if n < 0 or self.p + n > len(self.d):
         raise CPFehler(TEXTE["fehler_ende"])
      b = self.d[self.p:self.p + n]
      self.p += n
      return b

   def _u(self, fmt):
      return struct.unpack(fmt, self._n(struct.calcsize(fmt)))[0]

   def _utf(self, lang=False):
      """Java-Text mit Längenangabe (2 oder 8 Byte) lesen, Länge begrenzt. / Java string with length prefix, length capped."""
      n = self._u(">q" if lang else ">H")
      if n < 0 or n > MAX_TEXT:
         raise CPFehler(TEXTE["fehler_text"])
      roh = self._n(n)
      # „modified UTF-8“ von Java: NUL als C0 80; Ersatzzeichen statt Abbruch bei Beschädigung
      # Java's modified UTF-8: NUL as C0 80; replacement characters instead of failing when damaged
      return roh.replace(b"\xc0\x80", b"\x00").decode("utf-8", errors="replace")

   def _neu(self, obj):
      self.handles.append(obj)
      return len(self.handles) - 1

   def _verweis(self):
      """Rückverweis auf ein schon gelesenes Objekt auflösen; ungültige Verweise sind ein Fehler.
      resolves a back-reference to an object read earlier; invalid references are an error."""
      h = self._u(">i") - _HANDLE_BASIS
      if not 0 <= h < len(self.handles) or self.handles[h] is None:
         raise CPFehler(TEXTE["fehler_verweis"])
      return self.handles[h]

   def _tc(self):
      return self._u(">B")

   def _fehler_element(self, tc):
      return CPFehler(TEXTE["fehler_element"] % (tc, self.p - 1))

   # Texte (Feldinhalt bzw. Typname eines Objektfelds) / strings
   def _text_inhalt(self):
      """Text, Null oder Verweis auf einen Text lesen. / reads a string, null or a reference to a string."""
      tc = self._tc()
      if tc == TC_NULL:
         return None
      if tc == TC_REFERENCE:
         r = self._verweis()
         if not isinstance(r, str):
            raise CPFehler(TEXTE["fehler_verweis"])
         return r
      if tc in (TC_STRING, TC_LONGSTRING):
         s = self._utf(lang=tc == TC_LONGSTRING)
         self._neu(s)
         return s
      raise self._fehler_element(tc)

   def _klassenbeschreibung(self, tiefe=0):
      """Java-Klassenbeschreibung lesen; die Tiefe ist begrenzt, damit kaputte Dateien keine Endlosschleife auslösen.
      reads a Java class descriptor; depth is limited so broken files cannot cause endless recursion."""
      if tiefe > 4:
         raise CPFehler(TEXTE["fehler_tiefe"])
      tc = self._tc()
      if tc == TC_NULL:
         return None
      if tc == TC_REFERENCE:
         r = self._verweis()
         if not isinstance(r, dict):
            raise CPFehler(TEXTE["fehler_verweis"])
         return r
      if tc != TC_CLASSDESC:
         raise self._fehler_element(tc)
      name = self._utf()
      if name not in (_KLASSE, _ARRAYKLASSE):
         raise CPFehler(TEXTE["fehler_klasse"] % name)
      suid = self._u(">q")
      flags = self._u(">B")
      kd = dict(name=name, suid=suid, flags=flags, felder=[], ober=None)
      self._neu(kd)
      if flags & (SC_WRITE_METHOD | SC_EXTERNALIZABLE) or not flags & SC_SERIALIZABLE:
         raise CPFehler(TEXTE["fehler_flags"] % (name, flags))
      for _ in range(self._u(">H")):
         typ = chr(self._u(">B"))
         fname = self._utf()
         if typ in ("L", "["):
            self._text_inhalt()         # Typname, z. B. Ljava/lang/String; / type name
         elif typ not in _PRIM:
            raise CPFehler(TEXTE["fehler_feldtyp"] % typ)
         kd["felder"].append((typ, fname))
      # Klassen-Anmerkungen: nur TC_ENDBLOCKDATA erlaubt / class annotation: only TC_ENDBLOCKDATA allowed
      tc = self._tc()
      if tc != TC_ENDBLOCKDATA:
         raise self._fehler_element(tc)
      kd["ober"] = self._klassenbeschreibung(tiefe + 1)
      if kd["ober"] is not None:      # AccuStatic hat keine serialisierbare Oberklasse / no serialisable superclass
         raise CPFehler(TEXTE["fehler_klasse"] % kd["ober"]["name"])
      if name == _KLASSE:
         if suid != 1:
            self.hinweise.append(TEXTE["hinweis_suid"] % suid)
         namen = {f for _, f in kd["felder"]}
         for p in _PFLICHT:
            if p not in namen:
               raise CPFehler(TEXTE["fehler_feld_fehlt"] % p)
      return kd

   def _objekt(self):
      """Ein AccuStatic-Objekt (oder Null/Verweis) als CPEintrag lesen. / reads one AccuStatic object (or null/reference)."""
      tc = self._tc()
      if tc == TC_NULL:
         return None
      if tc == TC_REFERENCE:
         r = self._verweis()
         if not isinstance(r, CPEintrag):
            raise CPFehler(TEXTE["fehler_verweis"])
         return r
      if tc != TC_OBJECT:
         raise self._fehler_element(tc)
      kd = self._klassenbeschreibung()
      if kd is None or kd["name"] != _KLASSE:
         raise CPFehler(TEXTE["fehler_klasse"] % (kd["name"] if kd else "null"))
      e = CPEintrag(platz=0)
      idx = self._neu(None)          # Handle vor den Feldwerten vergeben (wie Java) / handle before field values
      werte = {}
      for typ, fname in kd["felder"]:
         if typ in ("L", "["):
            werte[fname] = self._text_inhalt()
         else:
            werte[fname] = self._u(_PRIM[typ])
      e.roh = werte
      self.handles[idx] = e
      return e

   def lesen(self):
      """Ganze Datei lesen: Kennung prüfen, dann das Feld von AccuStatic-Objekten. / reads the whole file: magic, then the array."""
      if not self.d:
         raise CPFehler(TEXTE["fehler_leer"])
      if self.d[:4] != _MAGIE:
         raise CPFehler(TEXTE["fehler_magie"])
      self.p = 4
      tc = self._tc()
      if tc != TC_ARRAY:
         raise self._fehler_element(tc)
      kd = self._klassenbeschreibung()
      if kd is None or kd["name"] != _ARRAYKLASSE:
         raise CPFehler(TEXTE["fehler_klasse"] % (kd["name"] if kd else "null"))
      self._neu(_FELD)
      n = self._u(">i")
      if not 0 <= n <= MAX_PLAETZE:
         raise CPFehler(TEXTE["fehler_anzahl"] % n)
      liste = [self._objekt() for _ in range(n)]
      if self.p < len(self.d):
         self.hinweise.append(TEXTE["hinweis_rest"] % (len(self.d) - self.p))
      if n != 40:
         self.hinweise.append(TEXTE["hinweis_anzahl"] % n)
      return liste


def _int(werte, name, vorgabe=0):
   """Ganzzahliges Feld holen (bool zählt als Zahl), sonst Fehler. / gets an integer field (bool counts), else error."""
   v = werte.get(name, vorgabe)
   if isinstance(v, bool):
      return int(v)
   if not isinstance(v, int):
      raise CPFehler(TEXTE["fehler_kein_feld"] % name)
   return v


def lesen_bytes(daten, pfad=""):
   """accu.alc aus Bytes lesen → CPDatenbank (Fehler als CPFehler).
   read accu.alc from bytes → CPDatenbank (errors as CPFehler)."""
   if len(daten) > MAX_GROESSE:
      raise CPFehler(TEXTE["fehler_gross"] % (len(daten), MAX_GROESSE))
   lsr = _Leser(bytes(daten))
   liste = lsr.lesen()
   db = CPDatenbank(pfad=pfad, hinweise=list(lsr.hinweise))
   for i, obj in enumerate(liste):
      if obj is None:
         db.eintraege.append(CPEintrag(platz=i + 1))
         continue
      w = obj.roh
      name = w.get("name")
      if name is not None and not isinstance(name, str):
         raise CPFehler(TEXTE["fehler_kein_feld"] % "name")
      e = CPEintrag(platz=i + 1, name=(name or "").strip(), cp_typ=_int(w, "type", CP_LEER),
                    zellen=_int(w, "cells"), kap_mah=_int(w, "capacity") / 10000.0,
                    lad_ma=_int(w, "chargeCurrent") / 10.0, entl_ma=_int(w, "dischargeCurrent") / 10.0,
                    pause_min=_int(w, "breakLoadUnload"), flags=_int(w, "flags"),
                    ladefaktor=_int(w, "loadFactor", CP_LADEFAKTOR_AUS), roh=dict(w))
      # Platz laut Datei (alcNr, 0-basiert); fehlt er, die Stelle im Feld / slot from the file, else array index
      if isinstance(w.get("alcNr"), int) and 0 <= w["alcNr"] < MAX_PLAETZE:
         e.platz = w["alcNr"] + 1
      # leer: Typ 255 (so legt ChargeProfessional unbenutzte Plätze an) oder gar keine Werte
      # empty: type 255 (how CP creates unused slots) or no values at all
      e.leer = e.cp_typ == CP_LEER or (not e.name and e.kap_mah <= 0 and e.zellen <= 0)
      db.eintraege.append(e)
   return db


def lesen(pfad):
   """Liest accu.alc mit Größenbegrenzung und liefert eine CPDatenbank.
   reads accu.alc with a size limit and returns a CPDatenbank."""
   try:
      groesse = os.path.getsize(pfad)
      if groesse > MAX_GROESSE:
         raise CPFehler(TEXTE["fehler_gross"] % (groesse, MAX_GROESSE))
      with open(pfad, "rb") as f:
         daten = f.read(MAX_GROESSE + 1)
   except OSError as ex:
      raise CPFehler(TEXTE["fehler_oeffnen"] % ex)
   return lesen_bytes(daten, pfad)


# --------------------------------------------------------------------------- Zuordnung / mapping
def _abrunden(wert, schritt):
   """Auf ein Vielfaches von schritt abrunden (nie größer) / round down to a multiple of schritt (never larger)."""
   return math.floor(wert / schritt + 1e-9) * schritt


def akkutyp_werte(e, datei=""):
   """CP-Eintrag → (Werte für vorlagen oder None, Hinweise). Unklar → kleinerer Wert: Kapazität und Ströme werden
   auf ganze mAh/mA abgerundet und nie größer als in der Datei übernommen.
   CP entry → (values for vorlagen or None, notes). Unclear → smaller value: never larger than in the file."""
   hinweise = []
   ok = True
   if e.akkutyp is None:
      hinweise.append(TEXTE["h_typ_unbekannt"] % e.cp_typ)
      ok = False
   cnenn = round(_abrunden(e.kap_mah, 1.0) / 1000.0, 3)
   if cnenn < 0.01:
      hinweise.append(TEXTE["h_kap_klein"]); ok = False
   elif cnenn > 500:
      hinweise.append(TEXTE["h_kap_gross"]); ok = False
   zellen = e.zellen
   if zellen < 1:
      hinweise.append(TEXTE["h_zellen_null"]); zellen = 1
   elif zellen > 40:
      hinweise.append(TEXTE["h_zellen_gross"] % zellen); ok = False
   stroeme = []
   for ma, art in ((e.lad_ma, TEXTE["ladestrom"]), (e.entl_ma, TEXTE["entladestrom"])):
      a = round(_abrunden(ma, 1.0) / 1000.0, 3)
      if a <= 0:
         hinweise.append(TEXTE["h_strom_fehlt"] % art)
         a = round(_abrunden(cnenn * 100.0, 1.0) / 1000.0, 3)   # 0,1 C, abgerundet / rounded down
      if a > CP_STROM_MAX_A:
         hinweise.append(TEXTE["h_strom_cp"] % art); a = CP_STROM_MAX_A
      if cnenn > 0 and a > 2 * cnenn:
         hinweise.append(TEXTE["h_strom_2c"] % art); a = round(_abrunden(2 * cnenn * 1000.0, 1.0) / 1000.0, 3)
      stroeme.append(a)
   if (ok and stroeme[0] <= 0) or (ok and stroeme[1] <= 0):
      ok = False
   if e.aktivator and e.cp_typ != CP_PB:
      hinweise.append(TEXTE["h_aktivator_nicht_pb"])
   if not ok:
      return None, hinweise
   notiz = TEXTE["notiz"] % (os.path.basename(datei or "accu.alc"), e.platz)
   if e.pause_min:
      notiz += TEXTE["notiz_pause"] % e.pause_min
   notiz += TEXTE["notiz_faktor"] % e.ladefaktor if e.ladefaktor_aktiv else TEXTE["notiz_faktor_aus"]
   if e.aktivator:
      notiz += TEXTE["notiz_aktivator"]
   akkutyp = e.akkutyp
   # Profil wie akku_anlegen.typ_anlegen: Lithium und Blei schonend / profile: lithium and lead gentle
   profil = "schonend" if akkutyp in (1, 4, 5, 6, 7, 9) else "normal"
   name = e.name or TEXTE["platzname"] % e.platz
   if name.startswith("Gast:"):           # für Gastakkus reserviert / reserved for guest batteries
      name = "CP " + name
   return dict(name=name, akkutyp=akkutyp, zellen=zellen, cnenn=cnenn, ilad=stroeme[0], ientl=stroeme[1],
               notiz=notiz, chemie=CP_TYPEN[e.cp_typ][2], profil=profil), hinweise


def _gleich(v, w):
   """Gleicher Akkutyp: Chemie (akkutyp), Zellen und Kapazität (±0,5 mAh) / same battery type."""
   return (int(v["akkutyp"]) == int(w["akkutyp"]) and int(v["zellen"]) == int(w["zellen"])
           and abs(float(v["cnenn"]) - float(w["cnenn"])) < 0.0005)


def _verbindung():
   from .akkudb import db
   return db()


def vorschau(cpdb, verbindung=None):
   """Vorschau mit Doppelprüfung → Liste von Zeilen (dict). Felder: eintrag, werte (oder None), status,
   status_text, hinweise, vorhanden_id, vorhanden_name, akku_vorhanden, aktion, waehlbar.
   preview with duplicate check → list of row dicts."""
   verbindung = verbindung or _verbindung
   with verbindung() as c:
      bestand = [dict(id=r[0], name=r[1], akkutyp=r[2], zellen=r[3], cnenn=r[4])
                 for r in c.execute("SELECT id,name,akkutyp,zellen,cnenn FROM vorlagen")]
      akkus = [(r[0], (r[1] or "").strip().lower()) for r in c.execute("SELECT nummer,bezeichnung FROM akkus")]
   namen = {b["name"].strip().lower() for b in bestand}
   zeilen = []
   neu_in_datei = []      # schon vorgesehene neue Akkutypen dieser Datei / new types planned from this file
   for e in cpdb.eintraege:
      z = dict(eintrag=e, werte=None, status=ST_LEER, status_text=TEXTE["status_leer"], hinweise=[],
               vorhanden_id=None, vorhanden_name="", akku_vorhanden=None, aktion=AKTION_NICHTS, waehlbar=False)
      zeilen.append(z)
      if e.leer:
         continue
      werte, hinweise = akkutyp_werte(e, cpdb.pfad)
      z["hinweise"] = hinweise
      if werte is None:
         z.update(status=ST_UNGUELTIG, status_text=TEXTE["status_ungueltig"])
         continue
      z["werte"] = werte
      z["waehlbar"] = True
      schluessel = werte["name"].strip().lower()
      treffer = next((b for b in bestand if b["name"].strip().lower() == schluessel and _gleich(b, werte)), None)
      if treffer:
         z.update(status=ST_VORHANDEN, status_text=TEXTE["status_vorhanden"], vorhanden_id=treffer["id"],
                  vorhanden_name=treffer["name"], aktion=AKTION_NICHTS)
      elif any(n["name"].strip().lower() == schluessel and _gleich(n, werte) for n in neu_in_datei):
         z.update(status=ST_DOPPELT, status_text=TEXTE["status_doppelt"], aktion=AKTION_NICHTS)
      else:
         name = werte["name"]
         if schluessel in namen:
            # Name schon vergeben (andere Werte) → eindeutiger Name / name taken (other values) → unique name
            basis = name
            i = 1
            while name.strip().lower() in namen:
               name = "%s (CP%s)" % (basis, "" if i == 1 else " %d" % i)
               i += 1
            werte["name"] = name
            z.update(status=ST_UMBENANNT, status_text=TEXTE["status_umbenannt"] % name)
         else:
            z.update(status=ST_NEU, status_text=TEXTE["status_neu"])
         z["aktion"] = AKTION_TYP
         namen.add(name.strip().lower())
         neu_in_datei.append(werte)
         aehnlich = next((b for b in bestand if _gleich(b, werte)), None)
         if aehnlich:
            z["hinweise"].append(TEXTE["aehnlich"] % aehnlich["name"])
      bez = (e.name or "").strip().lower()
      if bez:
         nr = next((n for n, b in akkus if b == bez), None)
         if nr:
            z["akku_vorhanden"] = nr
            z["hinweise"].append(TEXTE["akku_vorhanden"] % nr)
   return zeilen


def uebernehmen(zeilen, sichern=True, verbindung=None):
   """Gewählte Zeilen übernehmen (zeile["aktion"]). Vorher eine Sicherung „vor-import“ (sicherung.sichern).
   Liefert dict(typen=[namen], akkus=[nummern], uebersprungen=n, fehler=[texte], sicherung=pfad).
   import the chosen rows; a "vor-import" backup is made first."""
   from . import akku_anlegen as AA
   bericht = dict(typen=[], akkus=[], uebersprungen=0, fehler=[], sicherung="")
   arbeit = [z for z in zeilen if z.get("waehlbar") and z.get("werte") and z.get("aktion") in (AKTION_TYP, AKTION_TYP_AKKU)
             and not (z["status"] in (ST_VORHANDEN, ST_DOPPELT) and z["aktion"] == AKTION_TYP)]
   bericht["uebersprungen"] = len([z for z in zeilen if not z["eintrag"].leer]) - len(arbeit)
   if not arbeit:
      return bericht
   if sichern:
      try:
         from . import sicherung
         bericht["sicherung"] = sicherung.sichern("vor-import", kurven=False, melden=False)
      except Exception as ex:
         bericht["fehler"].append(TEXTE["sicherung_fehler"] % ex)
         return bericht
   verbindung = verbindung or _verbindung
   for z in arbeit:
      e, w = z["eintrag"], z["werte"]
      try:
         vid = z.get("vorhanden_id")
         if z["status"] == ST_DOPPELT:
            # Akkutyp wurde in diesem Lauf schon angelegt / type already created in this run
            with verbindung() as c:
               r = c.execute("SELECT id FROM vorlagen WHERE lower(trim(name))=? AND akkutyp=? AND zellen=?",
                             (w["name"].strip().lower(), w["akkutyp"], w["zellen"])).fetchone()
            vid = r[0] if r else None
         if vid is None:
            vid = AA.typ_anlegen(dict(w))["id"]
            bericht["typen"].append(w["name"])
         if z["aktion"] == AKTION_TYP_AKKU:
            a = AA.akku_anlegen(dict(vorlage_id=vid, bezeichnung=(e.name or w["name"])[:80],
                                     herkunft=TEXTE["herkunft"] % e.platz, notiz=w["notiz"]), wer=TEXTE["wer"])
            bericht["akkus"].append(a["nummer"])
      except Exception as ex:
         bericht["fehler"].append(TEXTE["fehler_zeile"] % (e.platz, e.name or "?", ex))
   return bericht
