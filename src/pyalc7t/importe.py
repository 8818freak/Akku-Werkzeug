# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Import von Meßreihen aus anderer Software und Umwandlung ins app-eigene .amw-Format.
# Mac app extension to pyalc7t (GPLv2 or later):
# import of measurement series from other software and conversion into the app's own .amw format.
#
# Reines Python-Modul: kein Qt, keine Datenbank (akkudb lädt Qt und wird daher NICHT importiert).
# Pure Python module: no Qt, no database (akkudb loads Qt and is therefore NOT imported).
#
# Unterstützte Quellen / supported sources:
#   - ELV ChargeProfessional (CSV-Export des Datenloggers) – lesen_chargeprofessional
#     ELV ChargeProfessional (CSV export of the data logger)
#   - Logview (www.logview.info, Export als CSV) – lesen_logview (heuristisch / heuristic)
#   - allgemeine CSV mit Spaltenzuordnung – lesen_csv
#     generic CSV with column mapping
#   - ältere eigene Mitschnitte (.amw) – lesen_amw, amw_zusammenfassung (unverändert übernehmen)
#     older own recordings (.amw) – taken over unchanged
#
# Alle Leser liefern eine Messreihe; zusammenfassung() berechnet die Kennwerte, als_amw() schreibt
# eine .amw-Datei, die akkudb.messdatei_lesen und gesundheit.amw_lesen vollständig auswerten.
# All readers return a Messreihe; zusammenfassung() computes the key figures, als_amw() writes an
# .amw file that akkudb.messdatei_lesen and gesundheit.amw_lesen fully understand.
#
import csv
import datetime
import io
import os
import re
import shutil
from dataclasses import dataclass, field
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

# Programmnamen wie in der App (akkudb.PROGRAMME) / program names as used by the app
PROGRAMMNAMEN = (T.kennung("Laden"), T.kennung("Entladen"), T.kennung("Entladen/Laden"), T.kennung("Test"),
                 T.kennung("Zyklisch"), T.kennung("Auffrischen"))

# Kleinster Strom, der noch als „fließt“ gilt (A) / smallest current still regarded as flowing (A)
I_MIN = 0.005


@dataclass
class Messreihe:
   """Eine importierte Meßreihe.
   An imported measurement series.

   start     – Beginn (datetime) oder None / start (datetime) or None
   punkte    – Liste (sek:int, u:float V, i:float A ≥ 0, richtung "L"/"E"/"")
               list of (sec:int, u:float V, i:float A >= 0, direction "L"/"E"/"")
   programm  – Programmname wie in der App / program name as in the app
   quelle    – Beschreibung der Quelle (Format + Dateiname) / description of the source
   hinweise  – Hinweise und Unsicherheiten beim Import / notes and uncertainties of the import
   meta      – zusätzliche Kopfwerte (z. B. aus .amw: kanal, zellen, cnenn, ilad, ientl)
               additional header values (e.g. from .amw)
   original  – Pfad einer .amw, die unverändert übernommen werden soll, sonst ""
               path of an .amw to be taken over unchanged, else ""
   """
   start: datetime.datetime | None = None
   punkte: list = field(default_factory=list)
   programm: str = ""
   quelle: str = ""
   hinweise: list = field(default_factory=list)
   meta: dict = field(default_factory=dict)
   original: str = ""


# --------------------------------------------------------------------------- Hilfen / helpers
def _text_lesen(pfad):
   """Datei als Text lesen: UTF-8 (auch mit BOM), sonst cp1252, zuletzt latin-1.
   Read file as text: UTF-8 (also with BOM), else cp1252, finally latin-1."""
   with open(pfad, "rb") as f:
      roh = f.read()
   for enc in ("utf-8-sig", "cp1252", "latin-1"):
      try:
         return roh.decode(enc), enc
      except UnicodeDecodeError:
         continue
   return roh.decode("latin-1", errors="replace"), "latin-1"


def _dateizeit(pfad):
   """Änderungszeit der Datei (als Ersatz-Startzeit) / modification time of the file (fallback start)."""
   try:
      return datetime.datetime.fromtimestamp(os.path.getmtime(pfad)).replace(microsecond=0)
   except OSError:
      return None


_RE_TAUSENDER = re.compile(r"^[+-]?\d{1,3}([.,]\d{3})+$")


def _zahl(text, dezimal="."):
   """Zahl aus Text, mit Dezimalkomma/-punkt und evtl. Tausendertrennern; None, wenn keine Zahl.
   Number from text, with decimal comma/point and possibly thousands separators; None if not a number."""
   if text is None:
      return None
   t = str(text).strip().replace("\u00a0", "").replace(" ", "").replace("'", "")
   if not t:
      return None
   anderes = "." if dezimal == "," else ","
   if dezimal in t:
      t = t.replace(anderes, "")        # Tausendertrenner / thousands separators
   elif anderes in t:
      # nur das andere Zeichen da: Tausendertrenner, wenn es so aussieht, sonst doch Dezimalzeichen
      # only the other character present: thousands separator if it looks like one, else decimal
      if _RE_TAUSENDER.match(t):
         t = t.replace(anderes, "")
      elif t.count(anderes) == 1:
         t = t.replace(anderes, dezimal)
      else:
         return None
   t = t.replace(",", ".")
   try:
      return float(t)
   except ValueError:
      return None


def _trenner_raten(zeilen):
   """Spaltentrenner raten: ; Tab , (in dieser Vorliebe) – der, der in den meisten Zeilen gleich oft vorkommt.
   Guess the column separator: ; tab , (in this order of preference) – the one with the most consistent count."""
   beste, wert = ";", -1
   for tr in (";", "\t", ","):
      zahlen = [z.count(tr) for z in zeilen if z.strip()]
      if not zahlen or max(zahlen) == 0:
         continue
      haeufig = max(set(zahlen), key=zahlen.count)
      if haeufig == 0:
         continue
      w = zahlen.count(haeufig) * 10 + haeufig
      if w > wert:
         beste, wert = tr, w
   return beste


def _dezimal_raten(werte, trenner):
   """Dezimaltrennzeichen raten aus Zellen mit Zahlen / guess the decimal separator from numeric cells."""
   if trenner == ",":
      return "."
   komma = punkt = 0
   for w in werte:
      w = w.strip()
      if not re.match(r"^[+-]?[\d.,]+$", w):
         continue
      if "," in w and "." in w:
         return "," if w.rfind(",") > w.rfind(".") else "."
      if "," in w:
         komma += 1
      elif "." in w and not _RE_TAUSENDER.match(w):
         punkt += 1
   return "," if komma > punkt else "."


def _zeilen_teilen(text, trenner):
   """CSV-Text in Zeilen mit Zellen zerlegen (Anführungszeichen erlaubt).
   Split CSV text into rows of cells (quotes allowed)."""
   return [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=trenner)]


def _ist_datenzeile(zellen, dezimal):
   n = sum(1 for c in zellen if _zahl(c, dezimal) is not None or _zeit_hms(c) is not None)
   return n >= 2 and n >= len([c for c in zellen if c]) - 1


_RE_HMS = re.compile(r"^(?:(\d+)[:.])?(\d{1,2}):(\d{1,2})(?:[.,](\d+))?$")


def _zeit_hms(text):
   """„hh:mm:ss“, „h:mm:ss.f“ oder „mm:ss“ in Sekunden, sonst None.
   "hh:mm:ss", "h:mm:ss.f" or "mm:ss" to seconds, else None."""
   m = _RE_HMS.match(str(text).strip())
   if not m:
      return None
   h = int(m.group(1)) if m.group(1) else 0
   s = h * 3600 + int(m.group(2)) * 60 + int(m.group(3))
   if m.group(4):
      s += float("0." + m.group(4))
   return s


_DATUMSFORMATE = ("%d.%m.%Y %H:%M:%S", "%d.%m.%y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
                  "%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S",
                  "%Y/%m/%d %H:%M:%S", "%d-%m-%Y %H:%M:%S")


def _datum_zeit(text):
   """Datum mit Uhrzeit in datetime (Sekundenbruchteile werden abgeschnitten), sonst None.
   Date with time to datetime (fractions of seconds are cut off), else None."""
   t = re.sub(r"[.,]\d+$", "", str(text).strip())
   for f in _DATUMSFORMATE:
      try:
         return datetime.datetime.strptime(t, f)
      except ValueError:
         continue
   return None


def _punkte_ordnen(roh, hinweise):
   """Rohpunkte (sek float, u, i, richtung) auf ganze Sekunden ab 0 bringen; je Sekunde nur der erste Punkt.
   Bring raw points (sec float, u, i, direction) to whole seconds from 0; only the first point per second."""
   if not roh:
      return []
   t0 = roh[0][0]
   aus, letzte, doppelt, rueck = [], None, 0, 0
   for s, u, i, r in roh:
      sek = int(round(s - t0))
      if letzte is not None and sek <= letzte:
         if sek < letzte:
            rueck += 1
         else:
            doppelt += 1
         continue
      aus.append((sek, float(u), abs(float(i)), r))
      letzte = sek
   if doppelt:
      hinweise.append(T.KText("c_importe.messwerte_derselben_sekunde_wie") % doppelt)
   if rueck:
      hinweise.append(T.KText("c_importe.messwerte_ruecklaeufiger_zeit_ausgelasse") % rueck)
   return aus


def _richtung_fuellen(punkte):
   """Richtungen ohne Angabe ("") mit der vorigen Phase auffüllen (am Anfang mit der ersten bekannten).
   Fill directions without value ("") with the previous phase (at the beginning with the first known)."""
   erste = next((p[3] for p in punkte if p[3]), "")
   aus, akt = [], erste
   for p in punkte:
      if p[3]:
         akt = p[3]
      aus.append((p[0], p[1], p[2], akt))
   return aus


def _glaetten(punkte, min_sek=60):
   """Kurze Ausreißer-Phasen (< min_sek zwischen gleichen Nachbarphasen) der Umgebung zuschlagen.
   Merge short outlier phases (< min_sek between equal neighbouring phases) into their surroundings."""
   p = list(punkte)
   laeufe = []                    # [richtung, von_index, bis_index]
   for k, q in enumerate(p):
      if q[3] and laeufe and laeufe[-1][0] == q[3]:
         laeufe[-1][2] = k
      elif q[3]:
         laeufe.append([q[3], k, k])
   for j in range(1, len(laeufe) - 1):
      r, a, b = laeufe[j]
      if laeufe[j - 1][0] == laeufe[j + 1][0] != r and p[b][0] - p[a][0] < min_sek:
         neu = laeufe[j - 1][0]
         for k in range(a, b + 1):
            p[k] = (p[k][0], p[k][1], p[k][2], neu)
         laeufe[j][0] = neu
   return p


def _phasenfolge(punkte):
   """Folge der Phasen (zusammengefaßt), z. B. ["E", "L"] / sequence of phases (merged)."""
   folge = []
   for p in _richtung_fuellen(punkte):
      if p[3] and (not folge or folge[-1] != p[3]):
         folge.append(p[3])
   return folge


def programm_ableiten(punkte, hinweise=None):
   """Programmname aus der Phasenfolge ableiten.
   Derive the program name from the phase sequence.

   nur L → Laden; nur E → Entladen; E L → Entladen/Laden; L E L → Test; L E → Test (Hinweis);
   drei oder mehr Wechsel bzw. E L E → Zyklisch.  „Auffrischen“ ist aus den Daten nicht erkennbar.
   only L → Laden; only E → Entladen; E L → Entladen/Laden; L E L → Test; L E → Test (note);
   three or more changes or E L E → Zyklisch.  "Auffrischen" (refresh) cannot be recognised from the data."""
   f = "".join(_phasenfolge(punkte))
   if hinweise is None:
      hinweise = []
   if f == "":
      hinweise.append(T.KText("c_importe.keine_stromrichtung_erkennbar_als"))
      return T.kennung("Laden")
   if f == "L":
      return T.kennung("Laden")
   if f == "E":
      return T.kennung("Entladen")
   if f == "EL":
      return "Entladen/Laden"
   if f == "LEL":
      return T.kennung("Test")
   if f == "LE":
      hinweise.append(T.KText("c_importe.phasenfolge_laden_entladen_ohne"))
      return T.kennung("Test")
   return T.kennung("Zyklisch")


def _richtung_aus_verlauf(seg):
   """Richtung eines Abschnitts aus dem Spannungsverlauf: steigt → "L", fällt → "E"; dazu „unsicher“.
   Direction of a segment from the voltage curve: rising → "L", falling → "E"; plus "uncertain" flag."""
   us = [p[1] for p in seg if p[2] > I_MIN] or [p[1] for p in seg]
   if len(us) < 2:
      return "", True
   n = max(1, len(us) // 5)
   anf = sum(us[:n]) / n
   end = sum(us[-n:]) / n
   diff = end - anf
   return ("L" if diff >= 0 else "E"), abs(diff) < 0.01


def _auto_richtung(roh, hinweise, kap=None):
   """Richtung je Abschnitt schätzen (Strom ohne Vorzeichen).  Neuer Abschnitt, wenn der Kapazitätszähler
   auf ~0 zurückfällt.  roh: Liste (sek, u, i, ""), kap: parallele Liste Kapazität (beliebige Einheit) oder None.
   Estimate direction per segment (unsigned current).  New segment when the capacity counter falls back
   to ~0.  roh: list (sec, u, i, ""), kap: parallel list of capacity (any unit) or None."""
   grenzen = [0]
   if kap:
      vor = None
      for k, c in enumerate(kap):
         if c is None:
            continue
         if vor is not None and vor > 0 and c <= max(0.05 * vor, 1e-9) and vor - c > 0:
            grenzen.append(k)
         vor = c
   grenzen.append(len(roh))
   aus = []
   for a, b in zip(grenzen, grenzen[1:]):
      seg = roh[a:b]
      r, unsicher = _richtung_aus_verlauf(seg)
      if unsicher and seg:
         hinweise.append(T.KText("c_importe.richtung_ab_unsicher_geschaetzt") % (
            int(seg[0][0] - roh[0][0]), T.kennung("Laden") if r == "L" else T.kennung("Entladen")))
      for p in seg:
         aus.append((p[0], p[1], p[2], r if p[2] > I_MIN else ""))
   if len(grenzen) > 2:
      hinweise.append(T.KText("c_importe.abschnitte_am_ruecksprung_kapazitaetszae") % (len(grenzen) - 1))
   hinweise.append(T.KText("c_importe.stromrichtung_quelle_enthalten_aus"))
   return aus


# --------------------------------------------------------------------------- Erkennen / detect
_RE_CP_KOPF = re.compile(r"^\s*(Nr|No)\.?\s*;\s*U in V\s*;\s*I in mA\s*;\s*C in mAh\s*;?\s*$", re.I)

_SP_ZEIT = re.compile(r"^(zeit|time|t)\b|zeit|time", re.I)
_SP_SPANNUNG = re.compile(r"spannung|voltage|^u\b|^v\b|volt", re.I)
_SP_STROM = re.compile(r"strom|current|^i\b|amp", re.I)
_SP_LADUNG = re.compile(r"ladung|kapazit|charge|capacity|^c\b|mah|\bah\b", re.I)
_SP_ZELLE = re.compile(r"zelle|cell|balancer|temp|leistung|power|energie|energy|widerstand|resist", re.I)
_SP_RICHTUNG = re.compile(r"richtung|modus|mode|status|phase|direction", re.I)


def erkennen(pfad):
   """Format einer Datei erkennen.
   Detect the format of a file.

   Liefert dict(format, trenner, dezimal, kopfzeile, spalten, beispiel):
   Returns dict(format, separator, decimal, header line, columns, example):
     format    – "chargeprofessional", "logview", "amw", "csv" oder "unbekannt"
     trenner   – Spaltentrenner (";" "," "\\t") bzw. None / column separator or None
     dezimal   – "," oder "." / "," or "."
     kopfzeile – Index (0-basiert) der Kopfzeile oder None / index (0-based) of the header line or None
     spalten   – Spaltennamen (bei fehlender Kopfzeile „Spalte 1“ …) / column names
     beispiel  – bis zu 5 Datenzeilen als Zellenlisten / up to 5 data rows as cell lists
   """
   erg = dict(format="unbekannt", trenner=None, dezimal=".", kopfzeile=None, spalten=[], beispiel=[], encoding=None)
   try:
      text, enc = _text_lesen(pfad)
   except OSError:
      return erg
   erg["encoding"] = enc
   zeilen = text.splitlines()
   kopf = [z for z in zeilen[:60]]
   # eigene Meßdatei / own measurement file
   if (zeilen and zeilen[0].startswith("# Messdatendatei des Programms pyalc7t")) or \
         (pfad.lower().endswith(".amw") and any(re.match(r"^\s+\d+\s+[\d.]+\s+[\d.]+\s*$", z) for z in kopf)):
      erg.update(format="amw", trenner=None, dezimal=".",
                 spalten=[T.kennung("Zeit [Sek]"), T.kennung("Spannung [V]"), T.kennung("Strom [A]")],
                 beispiel=[z.split() for z in zeilen if z.strip() and not z.startswith("#")][:5])
      return erg
   # ChargeProfessional
   for k, z in enumerate(kopf):
      if _RE_CP_KOPF.match(z):
         daten = [r for r in _zeilen_teilen("\n".join(zeilen[k + 1:k + 200]), ";") if len(r) >= 3]
         erg.update(format="chargeprofessional", trenner=";", kopfzeile=k,
                    spalten=[c.strip() for c in z.strip().rstrip(";").split(";")],
                    dezimal=_dezimal_raten([c for r in daten for c in r[1:]], ";"),
                    beispiel=daten[:5])
         return erg
   nichtleer = [z for z in kopf if z.strip()]
   if not nichtleer:
      return erg
   tr = _trenner_raten(nichtleer)
   tab = _zeilen_teilen("\n".join(kopf), tr)
   alle = [c for r in tab for c in r]
   dez = _dezimal_raten(alle, tr)
   kz = None
   for k, r in enumerate(tab):
      if _ist_datenzeile(r, dez):
         break
      if len([c for c in r if c]) >= 2 and not _ist_datenzeile(r, dez):
         kz = k
   daten = [r for r in tab[(kz + 1 if kz is not None else 0):] if _ist_datenzeile(r, dez)]
   breite = max((len(r) for r in daten), default=0)
   if kz is not None:
      spalten = tab[kz]
   else:
      spalten = [T.KText("c_importe.spalte_n") % (j + 1) for j in range(breite)]
   erg.update(format="csv" if daten else "unbekannt", trenner=tr, dezimal=dez, kopfzeile=kz,
              spalten=spalten, beispiel=daten[:5])
   if daten and kz is not None:
      z = _logview_spalten(spalten)
      if z["zeit"] is not None and z["spannung"] is not None and (z["strom"] is not None or z["ladung"] is not None):
         if "logview" in text[:3000].lower() or z["einheiten"]:
            erg["format"] = "logview"
   return erg


# --------------------------------------------------------------------------- ChargeProfessional
def lesen_chargeprofessional(pfad, start=None, intervall=5, richtung="auto"):
   """CSV-Export des ELV-ChargeProfessional-Datenloggers lesen.
   Read the CSV export of the ELV ChargeProfessional data logger.

   Kopfzeile „Nr;U in V;I in mA;C in mAh“ (englisch „No;…“), je Zeile Nr;U;I;C, Semikolon-getrennt,
   Dezimalkomma oder -punkt je nach Systemsprache, evtl. Tausenderpunkte.  Zeit = (Nr − erste Nr) × intervall.
   Strom 65535 oder leer = Pause/fehlender Meßwert (Strom 0).  Der Strom ist vorzeichenlos: richtung="auto"
   schätzt die Phasen (neuer Schritt, wenn C auf ~0 zurückfällt; Spannung steigt = Laden, fällt = Entladen);
   "laden"/"entladen" legt die Richtung für die ganze Datei fest.
   Header "Nr;U in V;I in mA;C in mAh" (English "No;…"), rows Nr;U;I;C separated by semicolons, decimal
   comma or point depending on system language, possibly thousands separators.  Time = (Nr − first Nr) ×
   interval.  Current 65535 or empty = pause/missing value (current 0).  The current is unsigned:
   richtung="auto" estimates the phases (new step when C falls back to ~0; rising voltage = charge,
   falling = discharge); "laden"/"entladen" fixes the direction for the whole file.

   Unsicherheit / uncertainty: die automatische Richtung ist geschätzt; ein Wechsel ohne Rücksprung des
   Kapazitätszählers wird nicht erkannt.  The automatic direction is an estimate; a change without the
   capacity counter falling back is not detected.
   """
   info = erkennen(pfad)
   text, _ = _text_lesen(pfad)
   zeilen = text.splitlines()
   k0 = info["kopfzeile"] if info["format"] == "chargeprofessional" else -1
   dez = info["dezimal"]
   hinweise, roh, kap, pausen = [], [], [], 0
   for r in _zeilen_teilen("\n".join(zeilen[k0 + 1:]), ";"):
      if len(r) < 3:
         continue
      nr, u = _zahl(r[0], dez), _zahl(r[1], dez)
      if nr is None or u is None or u >= 65535:
         continue
      i = _zahl(r[2], dez)
      c = _zahl(r[3], dez) if len(r) > 3 else None
      if i is None or i >= 65535:
         i = 0.0; pausen += 1
      if c is not None and c >= 65535:
         c = None
      roh.append((nr * intervall, u, i / 1000.0, ""))
      kap.append(c)
   if pausen:
      hinweise.append(T.KText("c_importe.zeilen_ohne_strommesswert_pause") % pausen)
   if richtung == "laden":
      roh = [(s, u, i, "L" if i > I_MIN else "") for s, u, i, _ in roh]
      hinweise.append(T.KText("c_importe.richtung_fest_als_laden"))
   elif richtung == "entladen":
      roh = [(s, u, i, "E" if i > I_MIN else "") for s, u, i, _ in roh]
      hinweise.append(T.KText("c_importe.richtung_fest_als_entladen"))
   else:
      roh = _auto_richtung(roh, hinweise, kap)
   reihe = Messreihe(start=start, quelle="ChargeProfessional-CSV %s" % os.path.basename(pfad), hinweise=hinweise)
   reihe.punkte = _punkte_ordnen(roh, hinweise)
   _start_ergaenzen(reihe, pfad)
   reihe.programm = programm_ableiten(reihe.punkte, hinweise)
   # Gegenprobe mit dem Kapazitätszähler des Geräts / cross-check with the device's capacity counter
   cmax = max((c for c in kap if c is not None), default=None)
   if cmax:
      reihe.meta["c_geraet_max_mah"] = cmax
   return reihe


def _start_ergaenzen(reihe, pfad):
   """Ohne Startzeit die Dateizeit nehmen und das als Hinweis vermerken.
   without a start time use the file time and add a note about it."""
   if reihe.start is None:
      reihe.start = _dateizeit(pfad)
      reihe.hinweise.append(T.KText("c_importe.startzeit_quelle_dateizeit_verwendet"))


# --------------------------------------------------------------------------- Logview
def _einheit(name):
   m = re.search(r"[\[(]\s*([^\])]+?)\s*[\])]", name)
   if m:
      return m.group(1).strip().lower()
   m = re.search(r"\bin\s+(\S+)\s*$", name, re.I)
   return m.group(1).lower() if m else ""


def _logview_spalten(spalten):
   """Spalten einer Logview-artigen Kopfzeile zuordnen / map the columns of a Logview-like header."""
   z = dict(zeit=None, spannung=None, strom=None, ladung=None, richtung=None, einheiten=False)
   for j, name in enumerate(spalten):
      n = name.strip()
      if not n:
         continue
      if _einheit(n):
         z["einheiten"] = True
      if _SP_ZELLE.search(n):
         continue
      if z["zeit"] is None and _SP_ZEIT.search(n):
         z["zeit"] = j
      elif z["ladung"] is None and _SP_LADUNG.search(n) and not _SP_STROM.search(n.split("[")[0]) \
            and not _SP_SPANNUNG.search(n.split("[")[0]):
         z["ladung"] = j
      elif z["spannung"] is None and _SP_SPANNUNG.search(n):
         z["spannung"] = j
      elif z["strom"] is None and _SP_STROM.search(n):
         z["strom"] = j
      elif z["richtung"] is None and _SP_RICHTUNG.search(n):
         z["richtung"] = j
   return z


def _faktor_zeit(einheit):
   return {"ms": 0.001, "s": 1, "sek": 1, "sec": 1, "min": 60, "h": 3600}.get(einheit, None)


def lesen_logview(pfad, start=None):
   """CSV-Export aus Logview (www.logview.info) lesen – heuristisch.
   Read a CSV export from Logview (www.logview.info) – heuristically.

   Das genaue Exportformat liegt nicht dokumentiert vor.  Erkannt wird die Kopfzeile an Spaltennamen
   (deutsch/englisch: Zeit/Time, Spannung/Voltage, Strom/Current, Ladung/Kapazität/Charge) mit Einheiten
   in eckigen oder runden Klammern ([s] [min] [h] [ms] oder hh:mm:ss, [V]/[mV], [A]/[mA], [mAh]/[Ah]).
   Trenner ; , oder Tab.  Negativer Strom = Entladen; ist der Strom nie negativ, wird die Richtung wie bei
   ChargeProfessional aus dem Spannungsverlauf geschätzt.  Ohne Einheit: Spannung > 100 gilt als mV, Strom
   wird als A angenommen (Hinweis).  Bei mehreren Spannungsspalten wird die erste ohne Zell-/Balancer-Bezug
   genommen.  Eine Startzeit wird aus Datum+Uhrzeit-Spalten übernommen, sonst die Dateizeit.
   The exact export format is not documented.  The header is recognised by column names (German/English:
   Zeit/Time, Spannung/Voltage, Strom/Current, Ladung/Kapazität/Charge) with units in brackets.
   Separator ; , or tab.  Negative current = discharge; if the current is never negative, the direction is
   estimated from the voltage curve as for ChargeProfessional.  Without unit: voltage > 100 is taken as mV,
   current as A (note).  With several voltage columns the first one without cell/balancer reference is used.
   A start time is taken from date+time columns, else the file time.
   """
   info = erkennen(pfad)
   hinweise = [T.KText("c_importe.logview_heuristisch")]
   if info["kopfzeile"] is None:
      raise ValueError("%s / %s" % T.beide("c_importe.keine_kopfzeile"))
   text, _ = _text_lesen(pfad)
   tab = _zeilen_teilen(text, info["trenner"] or ";")
   kopf = tab[info["kopfzeile"]]
   z = _logview_spalten(kopf)
   if z["zeit"] is None or z["spannung"] is None:
      raise ValueError("%s / %s" % T.beide("c_importe.spalten_fehlen"))
   dez = info["dezimal"]
   ez = _einheit(kopf[z["zeit"]])
   eu = _einheit(kopf[z["spannung"]])
   ei = _einheit(kopf[z["strom"]]) if z["strom"] is not None else ""
   ec = _einheit(kopf[z["ladung"]]) if z["ladung"] is not None else ""
   fz = _faktor_zeit(ez)
   fu = 0.001 if eu == "mv" else 1.0
   fi = 0.001 if ei == "ma" else 1.0
   if z["strom"] is not None and ei not in ("a", "ma"):
      hinweise.append(T.KText("c_importe.einheit_stroms_unbekannt_als"))
   fc = 1.0 if ec == "ah" else 0.001       # Ladung in Ah / charge in Ah
   roh, kap, vz_neg = [], [], False
   t_vor, tag_add, startzeit = None, 0, None
   for r in tab[info["kopfzeile"] + 1:]:
      if len(r) <= max(z["zeit"], z["spannung"]):
         continue
      tz = r[z["zeit"]]
      t = None
      if fz is not None:
         t = _zahl(tz, dez)
         t = t * fz if t is not None else None
      if t is None:
         t = _zeit_hms(tz)
         if t is not None and t_vor is not None and t + tag_add < t_vor - 3600:
            tag_add += 86400        # Mitternacht überschritten / midnight passed
         if t is not None:
            t += tag_add
      if t is None:
         dz = _datum_zeit(tz)
         if dz is not None:
            if startzeit is None:
               startzeit = dz
            t = (dz - startzeit).total_seconds()
      if t is None and fz is None:
         t = _zahl(tz, dez)
         if t is not None and not any("Zeiteinheit" in h for h in hinweise):
            hinweise.append(T.KText("c_importe.zeiteinheit_unbekannt_als_sekunden"))
      u = _zahl(r[z["spannung"]], dez)
      if t is None or u is None:
         continue
      u *= fu
      if not eu and u > 100:
         u /= 1000.0
      i = 0.0
      if z["strom"] is not None and len(r) > z["strom"]:
         i = (_zahl(r[z["strom"]], dez) or 0.0) * fi
      if i < -I_MIN:
         vz_neg = True
      c = _zahl(r[z["ladung"]], dez) if z["ladung"] is not None and len(r) > z["ladung"] else None
      ri = ""
      if z["richtung"] is not None and len(r) > z["richtung"]:
         ri = _richtung_text(r[z["richtung"]])
      roh.append([t, u, i, ri])
      kap.append(abs(c) * fc if c is not None else None)
      t_vor = t
   if not roh:
      raise ValueError("%s / %s" % T.beide("c_importe.keine_messwerte"))
   if z["strom"] is None and z["ladung"] is not None:
      _strom_aus_ladung(roh, kap)
      hinweise.append(T.KText("c_importe.strom_aus_ladung"))
   if any(p[3] for p in roh):
      roh = [(p[0], p[1], p[2], p[3] if abs(p[2]) > I_MIN else "") for p in roh]
   elif vz_neg:
      roh = [(p[0], p[1], p[2], ("L" if p[2] > 0 else "E") if abs(p[2]) > I_MIN else "") for p in roh]
      hinweise.append(T.KText("c_importe.richtung_aus_vorzeichen_stroms"))
   else:
      roh = _auto_richtung([tuple(p) for p in roh], hinweise, kap if any(c is not None for c in kap) else None)
   reihe = Messreihe(start=start or startzeit, quelle="Logview-CSV %s" % os.path.basename(pfad), hinweise=hinweise)
   reihe.punkte = _glaetten(_punkte_ordnen(roh, hinweise))
   _start_ergaenzen(reihe, pfad)
   reihe.programm = programm_ableiten(reihe.punkte, hinweise)
   return reihe


def _strom_aus_ladung(roh, kap):
   """Strom (A) aus der Ladungsänderung (Ah) zwischen Punkten / current (A) from the change of charge (Ah)."""
   for k in range(1, len(roh)):
      if kap[k] is None or kap[k - 1] is None:
         continue
      dt = roh[k][0] - roh[k - 1][0]
      if dt > 0:
         roh[k][2] = abs(kap[k] - kap[k - 1]) * 3600.0 / dt
   if len(roh) > 1:
      roh[0][2] = roh[1][2]


_RE_R_ENTL = re.compile(r"entl|disch|dchg|^e$|^d$", re.I)
_RE_R_LAD = re.compile(r"lad|charg|^chg|^l$|^c$", re.I)


def _richtung_text(t):
   """„Laden“/„Entladen“/„charge“/„discharge“ … in "L"/"E"/"" / text to direction."""
   t = (t or "").strip()
   if not t:
      return ""
   if _RE_R_ENTL.search(t):
      return "E"
   if _RE_R_LAD.search(t):
      return "L"
   return ""


# --------------------------------------------------------------------------- allgemeine CSV / generic CSV
def lesen_csv(pfad, zuordnung):
   """Allgemeine CSV mit vorgegebener Spaltenzuordnung lesen.
   Read a generic CSV with a given column mapping.

   zuordnung (dict), Spaltenindizes 0-basiert / column indices 0-based:
     zeit=idx|None, zeit_art="sekunden"|"minuten"|"hh:mm:ss"|"datum_zeit",
     spannung=idx, spannung_faktor=1|0.001 (0.001 bei mV),
     strom=idx|None, strom_faktor=1|0.001 (0.001 bei mA),
     strom_vorzeichen="laden_positiv"|"entladen_positiv"|"ohne",
     kapazitaet=idx|None, kapazitaet_faktor=1|0.001 (in Ah; 0.001 bei mAh),
     richtung=idx|None (Text wie „Laden“/„Entladen“/„charge“/„discharge“),
     kopfzeilen=n (zu überspringende Zeilen / lines to skip), trenner, dezimal,
     intervall (s, falls keine Zeitspalte / if there is no time column), start (datetime, optional).
   Ohne Richtungsspalte und bei strom_vorzeichen="ohne" wird die Richtung aus dem Spannungsverlauf
   geschätzt (Abschnitte am Rücksprung der Kapazitätsspalte).  Ohne Stromspalte, aber mit Kapazität,
   wird der Strom aus der Kapazitätsänderung berechnet.
   Without direction column and with strom_vorzeichen="ohne" the direction is estimated from the voltage
   curve (segments where the capacity column falls back).  Without current column but with capacity,
   the current is computed from the change of capacity.
   """
   zo = dict(zeit=None, zeit_art="sekunden", spannung=None, spannung_faktor=1.0, strom=None, strom_faktor=1.0,
             strom_vorzeichen="laden_positiv", kapazitaet=None, kapazitaet_faktor=1.0, richtung=None,
             kopfzeilen=0, trenner=None, dezimal=None, intervall=1.0, start=None)
   zo.update(zuordnung or {})
   if zo["spannung"] is None:
      raise ValueError("%s / %s" % T.beide("c_importe.spannung_fehlt"))
   text, _ = _text_lesen(pfad)
   zeilen = text.splitlines()[int(zo["kopfzeilen"] or 0):]
   tr = zo["trenner"] or _trenner_raten([z for z in zeilen[:40] if z.strip()])
   tab = _zeilen_teilen("\n".join(zeilen), tr)
   dez = zo["dezimal"] or _dezimal_raten([c for r in tab[:100] for c in r], tr)
   hinweise, roh, kap = [], [], []
   startzeit, t_vor, tag_add, zaehler = None, None, 0, 0
   for r in tab:
      if not r or len(r) <= zo["spannung"]:
         continue
      u = _zahl(r[zo["spannung"]], dez)
      if u is None:
         continue
      if zo["zeit"] is None:
         t = zaehler * float(zo["intervall"])
      else:
         if len(r) <= zo["zeit"]:
            continue
         tz, art = r[zo["zeit"]], zo["zeit_art"]
         if art == "minuten":
            t = _zahl(tz, dez); t = t * 60 if t is not None else None
         elif art == "hh:mm:ss":
            t = _zeit_hms(tz)
            if t is not None:
               if t_vor is not None and t + tag_add < t_vor - 3600:
                  tag_add += 86400
               t += tag_add
         elif art == "datum_zeit":
            dz = _datum_zeit(tz)
            t = None
            if dz is not None:
               startzeit = startzeit or dz
               t = (dz - startzeit).total_seconds()
         else:
            t = _zahl(tz, dez)
         if t is None:
            continue
      i = 0.0
      if zo["strom"] is not None and len(r) > zo["strom"]:
         i = (_zahl(r[zo["strom"]], dez) or 0.0) * float(zo["strom_faktor"])
      c = None
      if zo["kapazitaet"] is not None and len(r) > zo["kapazitaet"]:
         c = _zahl(r[zo["kapazitaet"]], dez)
         c = abs(c) * float(zo["kapazitaet_faktor"]) if c is not None else None
      ri = ""
      if zo["richtung"] is not None and len(r) > zo["richtung"]:
         ri = _richtung_text(r[zo["richtung"]])
      elif zo["strom"] is not None and zo["strom_vorzeichen"] in ("laden_positiv", "entladen_positiv") and abs(i) > I_MIN:
         pos = "L" if zo["strom_vorzeichen"] == "laden_positiv" else "E"
         ri = pos if i > 0 else ("E" if pos == "L" else "L")
      roh.append([t, u * float(zo["spannung_faktor"]), i, ri])
      kap.append(c)
      t_vor = t
      zaehler += 1
   if not roh:
      raise ValueError("%s / %s" % T.beide("c_importe.keine_messwerte"))
   if zo["strom"] is None:
      if zo["kapazitaet"] is not None:
         _strom_aus_ladung(roh, kap)
         hinweise.append(T.KText("c_importe.strom_aus_kapazitaet"))
      else:
         hinweise.append(T.KText("c_importe.weder_strom_kapazitaet_kapazitaeten"))
   if zo["zeit"] is None:
      hinweise.append(T.KText("c_importe.keine_zeitspalte_abstand_g") % float(zo["intervall"]))
   bekannt = zo["richtung"] is not None or (zo["strom"] is not None and zo["strom_vorzeichen"] != "ohne")
   if bekannt:
      roh = [(p[0], p[1], p[2], p[3] if abs(p[2]) > I_MIN else "") for p in roh]
      if zo["richtung"] is None and not any(p[3] == "E" for p in roh) and not any(p[3] == "L" for p in roh):
         hinweise.append(T.KText("c_importe.kein_strom_ueber_g") % I_MIN)
   else:
      roh = _auto_richtung([tuple(p) for p in roh], hinweise, kap if any(c is not None for c in kap) else None)
   reihe = Messreihe(start=zo["start"] or startzeit, quelle="CSV %s" % os.path.basename(pfad), hinweise=hinweise)
   reihe.punkte = _glaetten(_punkte_ordnen(roh, hinweise))
   _start_ergaenzen(reihe, pfad)
   reihe.programm = programm_ableiten(reihe.punkte, hinweise)
   return reihe


# --------------------------------------------------------------------------- eigene .amw / own .amw
_RE_AMW_DATEN = re.compile(r"^\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s*$")      # wie gesundheit._RE_DATEN
_RE_AMW_NOTIZ = re.compile(r"^#\s+(\d{6})\s+(.*)$")                     # wie gesundheit._RE_NOTIZ


def amw_zusammenfassung(pfad):
   """Kopf, Schluß und Kennwerte einer .amw – nachgebildet nach akkudb.messdatei_lesen (ohne Qt).
   Header, trailer and key figures of an .amw – modelled on akkudb.messdatei_lesen (without Qt)."""
   d = dict(pfad=pfad, start=None, kanal=None, programm="?", zellen=None, cnenn=None,
            dauer=0, geladen=None, entladen=None, umax=0.0, umin=None, dp=None, ergebnis=T.KText("c_importe.unvollstaendig"), n=0)
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         zeilen = f.read().splitlines()
   except OSError:
      return None
   for z in zeilen:
      if z.startswith("#"):
         m = re.search(r"angelegt (\d\d-\d\d-\d{4}) (\d\d:\d\d:\d\d)", z)
         if m:
            d["start"] = datetime.datetime.strptime(m.group(1) + " " + m.group(2), "%d-%m-%Y %H:%M:%S")
         m = re.search(r"Kanal:\s+(\d)\s+Programm:\s+(.+)$", z)
         if m:
            d["kanal"] = int(m.group(1)); d["programm"] = m.group(2).strip()
         m = re.search(r"Zellenzahl:\s+(\d+)", z)
         if m: d["zellen"] = int(m.group(1))
         m = re.search(r"Nennkapazit\S*:\s+([\d.]+)", z)
         if m: d["cnenn"] = float(m.group(1))
         m = re.search(r"entladene Kapazit\S*\s+([\d.]+)", z)
         if m: d["entladen"] = max(d["entladen"] or 0, float(m.group(1)))
         m = re.search(r"Zuletzt geladen:\s+([\d.]+)", z)
         if m: d["geladen"] = float(m.group(1))
         m = re.search(r"Zuletzt entladen:\s+([\d.]+)", z)
         if m: d["entladen"] = max(d["entladen"] or 0, float(m.group(1)))
         m = re.search(r"Delta-Peak Spannung:\s+([\d.]+)", z)
         if m: d["dp"] = float(m.group(1))
         if "Programmende" in z and d["ergebnis"] == "unvollständig":
            d["ergebnis"] = "beendet"
         if "Abbruch" in z:
            d["ergebnis"] = T.KText("c_importe.abbruch") + z.split("Abbruch:", 1)[-1].strip()[:60]
         continue
      t = z.split()
      if len(t) >= 3:
         try:
            sek, u = int(t[0]), float(t[1])
         except ValueError:
            continue
         d["dauer"] = sek; d["n"] += 1
         d["umax"] = max(d["umax"], u)
         d["umin"] = u if d["umin"] is None else min(d["umin"], u)
   if d["programm"].startswith("Entl.") or d["programm"] == "Entladen/Laden":
      d["programm"] = "Entladen/Laden"
   return d


def lesen_amw(pfad, start=None):
   """Ältere eigene Meßdatei (.amw) lesen; als_amw übernimmt sie dann unverändert (Kopie).
   Phasen wie gesundheit.amw_lesen: aus den Notizen „Umgeschaltet auf …“.
   Read an older own measurement file (.amw); als_amw then takes it over unchanged (copy).
   Phases as in gesundheit.amw_lesen: from the notes "Umgeschaltet auf …"."""
   info = amw_zusammenfassung(pfad)
   if info is None:
      raise ValueError("%s / %s" % T.beide("c_importe.datei_nicht_lesbar"))
   with open(pfad, encoding="utf-8", errors="replace") as f:
      zeilen = f.read().splitlines()
   punkte, phase, offen = [], None, []
   meta = dict(kanal=info["kanal"], zellen=info["zellen"], cnenn=info["cnenn"])
   for z in zeilen:
      if z.startswith("#"):
         for rx, feld in ((T.kennung(r"Ladestrom:\s+([\d.]+) A"), "ilad"), (T.kennung(r"Entladestrom:\s+([\d.]+) A"),
                                                                            "ientl")):
            m = re.search(rx, z)
            if m and feld not in meta:
               meta[feld] = float(m.group(1))
         m = re.search(r"Akkutyp:\s+(\S.*)$", z)
         if m and "akkutyp_text" not in meta:
            meta["akkutyp_text"] = m.group(1).strip()
         m = _RE_AMW_NOTIZ.match(z)
         if not m:
            continue
         text = m.group(2)
         neu = "E" if text.startswith("Umgeschaltet auf Entladen") else ("L" if text.startswith("Umgeschaltet auf Laden") else None)
         if neu:
            for k in offen:
               punkte[k][3] = "L" if neu == "E" else "E"
            offen, phase = [], neu
         continue
      m = _RE_AMW_DATEN.match(z)
      if m:
         punkte.append([int(m.group(1)), float(m.group(2)), float(m.group(3)), phase or ""])
         if phase is None:
            offen.append(len(punkte) - 1)
   prog = (info["programm"] or "").lower()
   if offen:
      if prog.startswith("laden"):
         ph = "L"
      elif prog == "entladen":
         ph = "E"
      else:
         ph, _ = _richtung_aus_verlauf([tuple(punkte[k]) for k in offen])
      for k in offen:
         punkte[k][3] = ph
   reihe = Messreihe(start=start or info["start"], punkte=[tuple(p) for p in punkte],
                     programm=info["programm"] if info["programm"] in PROGRAMMNAMEN else programm_ableiten(punkte),
                     quelle=T.KText("c_importe.eigene_messdatei") % os.path.basename(pfad), meta=meta, original=pfad)
   if reihe.start is None:
      _start_ergaenzen(reihe, pfad)
   reihe.meta["ergebnis"] = info["ergebnis"]
   return reihe


# --------------------------------------------------------------------------- Auswertung / evaluation
def _phasen(punkte):
   """Zusammenhängende Phasen: Liste dict(richtung, von, bis, ah, umax, ulast, punkte).
   Integration I·dt (Trapez) nur innerhalb einer Phase; das Intervall über einen Wechsel zählt nicht.
   Contiguous phases: list of dict(direction, from, to, ah, umax, ulast, points).
   Integration I·dt (trapezoid) only within a phase; the interval across a change is not counted."""
   ph = []
   vor = None
   for p in _richtung_fuellen(punkte):
      if not ph or ph[-1]["richtung"] != p[3]:
         ph.append(dict(richtung=p[3], von=p[0], bis=p[0], ah=0.0, umax=p[1], ulast=p[1], n=0))
         vor = None
      a = ph[-1]
      if vor is not None:
         a["ah"] += (vor[2] + p[2]) / 2.0 * (p[0] - vor[0]) / 3600.0
      a["bis"], a["ulast"], a["umax"], a["n"] = p[0], p[1], max(a["umax"], p[1]), a["n"] + 1
      vor = p
   return ph


def zusammenfassung(reihe):
   """Kennwerte einer Messreihe.
   Key figures of a Messreihe.

   Liefert dict(geladen, entladen [Ah], umax, umin [V], dauer [s], dp [V], n, phasen):
   Returns dict(charged, discharged [Ah], umax, umin [V], duration [s], delta-peak [V], n, phases):
     geladen  – Ladung der letzten Ladephase / charge of the last charging phase
     entladen – Ladung der letzten vollständigen Entladephase (einer, auf die noch Laden folgt;
                sonst der letzten) / charge of the last complete discharge phase (one followed by
                charging; else the last one)
     dp       – Delta-Peak der letzten Ladephase (Höchstwert − letzter Wert) / delta peak of the last
                charging phase (maximum − last value)
   """
   pk = reihe.punkte
   ph = _phasen(pk)
   lad = [p for p in ph if p["richtung"] == "L"]
   ent = [p for p in ph if p["richtung"] == "E"]
   voll = [p for k, p in enumerate(ph) if p["richtung"] == "E" and k + 1 < len(ph) and ph[k + 1]["richtung"] == "L"]
   letzte_e = voll[-1] if voll else (ent[-1] if ent else None)
   return dict(geladen=round(lad[-1]["ah"], 4) if lad else 0.0,
               entladen=round(letzte_e["ah"], 4) if letzte_e else 0.0,
               umax=max((p[1] for p in pk), default=0.0),
               umin=min((p[1] for p in pk), default=0.0),
               dauer=(pk[-1][0] - pk[0][0]) if pk else 0,
               dp=round(max(0.0, lad[-1]["umax"] - lad[-1]["ulast"]), 4) if lad else 0.0,
               n=len(pk),
               phasen=[dict(richtung=p["richtung"], von=p["von"], bis=p["bis"], ah=round(p["ah"], 4)) for p in ph])


# --------------------------------------------------------------------------- Schreiben / write
def _sauber(text):
   """Freitext für eine Kommentarzeile entschärfen (keine Zeilenumbrüche, keine Schlüsselwörter der Leser).
   Defuse free text for a comment line (no line breaks, no keywords of the readers)."""
   t = " ".join(str(text).split())
   for wort, ersatz in ((T.kennung("Abbruch"), T.kennung("Abbr.")), (T.kennung("Programmende"), T.kennung("Programm-Ende")), (T.kennung("Programm:"), T.kennung("Programm")),
                        (T.kennung("Kanal:"), T.kennung("Kanal")), (T.kennung("entladene Kapazit"),
                                                                    T.kennung("entladene Kap.")),
                        (T.kennung("Nennkapazit"), "Nenn-Kapazit"), (T.kennung("Zuletzt"), "zuletzt"), ("angelegt",
                                                                                                        "erstellt"),
                        (T.kennung("Umgeschaltet"), "umgeschaltet"), (T.kennung("Messwert beim"),
                                                                      T.kennung("Meßwert beim")),
                        ("strom:", "strom"), (T.kennung("Zellenzahl:"), T.kennung("Zellenzahl")), ("Delta-Peak",
                                                                                                   T.kennung("Delta Peak"))):
      t = t.replace(wort, ersatz)
   return t


def als_amw(reihe, ziel, kanal=1, zellen=0, cnenn=0.0, ilad=0.0, ientl=0.0, akkutyp_text="NiCd/NiMH"):
   """Messreihe als .amw-Datei schreiben (Format wie alckanal.open_log/write_log_mess/close_log).
   Write a Messreihe as .amw file (format as alckanal.open_log/write_log_mess/close_log).

   Bei einer aus .amw gelesenen Reihe (reihe.original) wird die Datei unverändert kopiert.
   Bei jedem Richtungswechsel stehen wie in alckanal die Notizen „Messwert beim Umschalten …“ und
   „Umgeschaltet auf …“ (der Umschalt-Meßwert selbst wird – wie im Gerätebetrieb – nicht als Datenzeile
   geschrieben).  Ohne Startzeit: Dateizeit der Quelle bzw. jetzt.  Liefert den Zielpfad.
   For a series read from .amw (reihe.original) the file is copied unchanged.
   At every change of direction the notes "Messwert beim Umschalten …" and "Umgeschaltet auf …" are
   written as in alckanal (the switching value itself is – as in device operation – not written as data
   line).  Without start time: file time of the source or now.  Returns the target path.
   """
   if reihe.original and os.path.isfile(reihe.original):
      if os.path.abspath(reihe.original) != os.path.abspath(ziel):
         shutil.copy2(reihe.original, ziel)
      return ziel
   kanal = min(max(int(kanal or 1), 1), 9)
   zs = zusammenfassung(reihe)
   pk = _richtung_fuellen(reihe.punkte)
   ph = _phasen(reihe.punkte)
   start = reihe.start or datetime.datetime.now().replace(microsecond=0)
   programm = reihe.programm if reihe.programm in PROGRAMMNAMEN else programm_ableiten(reihe.punkte)
   unenn = (zellen or 0) * (2.0 if "blei" in (akkutyp_text or "").lower() else 1.2)
   t0 = pk[0][0] if pk else 0
   aus = []
   w = aus.append
   w("# Messdatendatei des Programms pyalc7t angelegt %s %s\n" % (start.strftime("%d-%m-%Y"), start.strftime("%H:%M:%S")))
   w("#\n")
   w("# Konfiguration des Kanals\n")
   w("#\n")
   w("# Einstellungen beim Start der Aufzeichnung:\n")
   w("# Kanal:         %6d         Programm:     %s\n" % (kanal, programm))
   w("# Zellenzahl:    %6d         Akkutyp:      %s\n" % (int(zellen or 0), _sauber(akkutyp_text)))
   w("# Nennspannung:  %6.2f V     Ladestrom:    %5.3f A\n" % (unenn, float(ilad or 0)))
   w("# Nennkapazität: %6.3f Ah    Entladestrom: %5.3f A\n" % (float(cnenn or 0), float(ientl or 0)))
   w("#\n")
   w("# Importiert aus %s\n" % _sauber(reihe.quelle or "?"))
   for h in reihe.hinweise:
      w("# Hinweis zum Import: %s\n" % _sauber(h))
   w("#\n")
   w("# Messwerte\n")
   w("# Zeit [Sek] Spannung [V] Strom [A]\n")
   k_phase = 0
   for k, p in enumerate(pk):
      sek = p[0] - t0
      if k > 0 and p[3] != pk[k - 1][3]:
         alt = ph[k_phase]
         k_phase += 1
         w("# %06d %s\n" % (sek, T.kennung("Messwert beim Umschalten: %1.3f V %1.3f A") % (p[1], p[2])))
         if alt["richtung"] == "L":
            dp = max(0.0, alt["umax"] - alt["ulast"])
            w("# %06d %s\n" % (sek,
                               T.kennung("Umgeschaltet auf Entladen - geladene Kapazität %6.3f Ah - Delta-Peak %5.3f V") % (alt["ah"], dp)))
         else:
            w("# %06d %s\n" % (sek, T.kennung("Umgeschaltet auf Laden - entladene Kapazität %6.3f Ah") % alt["ah"]))
         continue
      w("  %06d        %2.3f      %1.3f\n" % (sek, p[1], abs(p[2])))
   lad = [a for a in ph if a["richtung"] == "L"]
   ent = [a for a in ph if a["richtung"] == "E"]
   w("#\n")
   w("# Programmende\n")
   w("# Zuletzt geladen:     %6.3f Ah\n" % (lad[-1]["ah"] if lad else 0.0))
   w("# Zuletzt entladen:    %6.3f Ah\n" % (ent[-1]["ah"] if ent else 0.0))
   w("# Maximalspannung:     %6.3f V \n" % zs["umax"])
   w("# Minimalspannung:     %6.3f V \n" % zs["umin"])
   w("# Delta-Peak Spannung: %6.3f V \n" % zs["dp"])
   with open(ziel, "w", encoding="utf-8") as f:
      f.write("".join(aus))
   return ziel


# --------------------------------------------------------------------------- Bequemlichkeit / convenience
def lesen(pfad, **kw):
   """Datei mit dem passenden Leser öffnen (für allgemeine CSV ist kw["zuordnung"] nötig).
   Open a file with the matching reader (generic CSV needs kw["zuordnung"])."""
   fmt = erkennen(pfad)["format"]
   if fmt == "chargeprofessional":
      return lesen_chargeprofessional(pfad, **{k: v for k, v in kw.items() if k in ("start", "intervall", "richtung")})
   if fmt == "logview":
      return lesen_logview(pfad, start=kw.get("start"))
   if fmt == "amw":
      return lesen_amw(pfad, start=kw.get("start"))
   if fmt == "csv" and kw.get("zuordnung") is not None:
      return lesen_csv(pfad, kw["zuordnung"])
   raise ValueError("%s / %s" % (T.t("c_importe.zuordnung_fehlt", "de", format=fmt), T.t("c_importe.zuordnung_fehlt",
                                                                                         "en", format=fmt)))
