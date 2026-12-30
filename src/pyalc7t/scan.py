# -*- coding: utf-8 -*-
# Mac-App 0.4.0: gescannte Inhalte auflösen (QR-Etikett, ältere Schemata, Akkunummer, EAN/GTIN der Vorlage) – ohne
# Qt, für die HTTP-API (/api/v1/scan), die Webseite und eine spätere Android-App.
# Mac app 0.4.0: resolve scanned content (QR label, older schemes, battery number, EAN/GTIN) – without Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

from . import texte as T
import os
import re
import sqlite3
import urllib.parse

# wie etiketten.py (dort mit Qt) / as in etiketten.py (which needs Qt)
_RE_KENNUNG = re.compile(r"^(?:akkuwerkzeug|de\.mathias\.alc7000|alc)\s*(?::|ö)\s*(?://|--|/-|-/)?\s*akku\s*[/-]\s*(.+?)\s*$", re.I)


def ean_gueltig(t):
   """Prüfziffer von EAN-8, UPC-A (12), EAN-13 und GTIN-14. / check digit."""
   if not t.isdigit() or len(t) not in (8, 12, 13, 14):
      return False
   z = [int(c) for c in t]
   summe = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(z[:-1])))
   return (10 - summe % 10) % 10 == z[-1]


def zerlegen(text):
   """Ordnet den gescannten Text einer Art zu. / classifies the scanned text.
   → ("kennung", nummer) | ("ean", ziffern) | ("nummer", text) | ("unbekannt", text)."""
   t = str(text or "").strip().strip("\x00\r\n\t ")
   if not t:
      return "unbekannt", ""
   # Mac-App 0.6.0: Kurzformat der Etiketten „AW:<Nummer>“ (DataMatrix) / short label format
   k = re.match(r"^AW\s*(?::|ö)\s*(\S.*?)\s*$", t, re.I)
   if k:
      return "kennung", k.group(1)
   m = _RE_KENNUNG.match(t)
   if m:
      rest = re.split(r"[?#]", m.group(1), 1)[0].rstrip("/")
      nr = urllib.parse.unquote(rest).strip()
      return ("kennung", nr) if nr else ("unbekannt", t)
   if "://" in t or re.match(r"^[a-z][a-z0-9.+-]*:", t, re.I):
      return "unbekannt", t
   if ean_gueltig(t):
      return "ean", t
   return "nummer", t


def _schluessel(nr):
   nr = (nr or "").strip()
   return str(int(nr)) if nr.isdigit() else nr.lower()


def _gast_schluessel(nr):
   """Mac-App 0.8.5: Gastnummern in jeder Schreibweise gleich: „G-001“, „G001“, „g-1“, „G1“ → „g-1“, sonst None.
   0.8.5: guest numbers in any spelling are equal ("G-001", "G001", "g-1", "G1" → "g-1"), else None."""
   m = re.fullmatch(r"[gG]\s*-?\s*0*(\d{1,6})", (nr or "").strip())
   return "g-%d" % int(m.group(1)) if m else None


def _akku(nr, dbpfad):
   """Akku aus der Datenbank (nur lesen, ohne Qt). / battery from the database (read only, without Qt)."""
   if not os.path.exists(dbpfad):
      return None
   try:
      c = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(dbpfad), uri=True, timeout=5)
   except sqlite3.Error:
      return None
   try:
      k, kg = _schluessel(nr), _gast_schluessel(nr)
      ersatz = None
      for zeile in c.execute("SELECT a.nummer, a.bezeichnung, a.herkunft, v.name, v.akkutyp, v.zellen, v.cnenn "
                             "FROM akkus a LEFT JOIN vorlagen v ON v.id = a.vorlage_id"):
         d = dict(nummer=zeile[0], bezeichnung=zeile[1] or "", herkunft=zeile[2] or "", vorlage=zeile[3] or "",
                  akkutyp=zeile[4], zellen=zeile[5], cnenn_ah=zeile[6])
         if _schluessel(zeile[0]) == k:
            return d                            # genaue Schreibweise geht vor / exact spelling wins
         if kg and ersatz is None and _gast_schluessel(zeile[0]) == kg:
            ersatz = d                          # Gastnummer in anderer Schreibweise / guest number, other spelling
      if ersatz is not None:
         return ersatz
   except sqlite3.Error:
      return None
   finally:
      c.close()
   return None


def _vorlagen_mit_ean(ean):
   """Alle Katalog-Vorlagen mit dieser EAN (führende Nullen egal). / all catalogue templates with this EAN
   (leading zeros ignored)."""
   from . import akkukatalog
   from . import archivlinks as ARL
   erg = []
   for v in akkukatalog.alle()["vorlagen"].values():
      e = v.get("ean") or []
      e = [e] if isinstance(e, str) else e
      if any(str(x).strip().lstrip("0") == ean.lstrip("0") for x in e):
         erg.append(dict(id=v.get("id", ""), hersteller=v.get("hersteller", ""), modell=v.get("modell", ""),
                         bezeichnung=v.get("bezeichnung", ""), akkutyp=v.get("akkutyp", ""), zellen=v.get("zellen"),
                         c_typ_mah=v.get("c_typ_mah"),
                         # Mac-App 0.9.2: ergänzend Quellen-Link und Archivkopie / plus source link and archive copy
                         **ARL.api_felder(v.get("quelle"))))
   return erg


def aufloesen(text, dbpfad=None):
   """Gescannten Inhalt deuten; liefert ein Ergebnis für die API (JSON-tauglich):
      art: "akku" | "neu" | "vorlage" | "unbekannt", eingabe, nummer, akku{…}, vorlagen[…], meldung.
   Interpret scanned content; the result is JSON-ready and has the same keys."""
   from . import plattform
   dbpfad = dbpfad or os.path.join(plattform.daten_ordner(), "akkus.sqlite")
   art, wert = zerlegen(text)
   erg = dict(eingabe=str(text or "")[:200], art="unbekannt", nummer=None, akku=None, vorlagen=[], meldung="")
   if art == "kennung" or art == "nummer":
      a = _akku(wert, dbpfad)
      if a:
         erg.update(art="akku", nummer=a["nummer"], akku=a, meldung=T.t("c_api_texte.m_akku", "de") % a["nummer"])
         return erg
      if art == "kennung":
         erg.update(art="neu", nummer=wert, meldung=T.t("vm093i.u_nicht_erfasst", "de") % wert)
         return erg
   if art == "ean" or (art == "nummer" and wert.isdigit()):
      a = _akku(wert, dbpfad) if art == "ean" else None
      if a:                                   # Akkunummer, die zufällig wie eine EAN aussieht / number looking like EAN
         erg.update(art="akku", nummer=a["nummer"], akku=a, meldung=T.t("c_api_texte.m_akku", "de") % a["nummer"])
         return erg
      v = _vorlagen_mit_ean(wert)
      if v:
         erg.update(art="vorlage", vorlagen=v, meldung=T.t("c_scan.passende_vorlage_n", "de") % len(v))
         return erg
      if art == "ean":
         erg.update(meldung=T.t("c_api_texte.m_strichcode_ist_keiner_vorlage_zugeordnet", "de") % wert)
         return erg
   if art == "nummer":
      erg.update(art="neu", nummer=wert, meldung=T.t("vm093i.u_nicht_erfasst", "de") % wert)
      return erg
   erg["meldung"] = T.t("c_api_texte.keine_akku_kennung", "de")
   return erg
