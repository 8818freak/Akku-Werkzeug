# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Akkuvorlagen-Katalog – Herstellerdaten als TOML-Sammlungen, schreibgeschützt VOR der SQLite-Tabelle `vorlagen`.
#
#   * Mitgelieferte Sammlung: pyalc7t/akkuvorlagen/*.toml im Programm (wird beim Update ersetzt).
#   * Eigene Sammlungen: <Datenordner>/Akkuvorlagen/*.toml (vom Update nie angefaßt); gleiche id ersetzt
#     die mitgelieferte Vorlage; ist die mitgelieferte neuer (version), gibt es einen Hinweis.
#   * „Als Akkutyp übernehmen“ legt eine Zeile in `vorlagen` an (katalog_id, katalog_version, kennung).
#     Steigt später die Katalogversion, zeigt die App einen Feldvergleich und übernimmt nur auf Ja.
#   * Import: TOML, CSV, ChargeProfessional accu.alc (Java-Serialisierung), ISI/TUM-XLSX (CC BY 4.0,
#     wird nicht mitgeliefert); Export: TOML, CSV.
#   * Vorlage → Gerätetyp über die Chemie-Zuordnung der Treiberdatei (akkutypen[].app), Ströme auf die
#     Grenzen des Geräts gekappt (Kanalgrenzen, lade_c_max/entlade_c_max).
#
# Battery template catalogue – manufacturer data as TOML collections, read-only IN FRONT OF the SQLite table
# `vorlagen`. Built-in collection in the program (replaced on update), own collections in the data folder
# (never touched by updates); same id replaces; field comparison and confirmation when the catalogue version
# rises. Import TOML/CSV/accu.alc/ISI-XLSX, export TOML/CSV; mapping to device types via driver files.
#
import csv
import datetime
import io
import os
import re
import struct
import tomllib
import zipfile
import xml.etree.ElementTree as ET

from .alccore import *

# Lizenz der mitgelieferten Sammlung (gilt auch für exportierte Vorlagen daraus)
# licence of the built-in collection (also applies to templates exported from it)
LIZENZ = "CC BY 4.0"
NAMENSNENNUNG = "Mathias Akku-Werkzeug"
LIZENZ_LINK = "https://creativecommons.org/licenses/by/4.0/deed.de"
FORMAT = "akku-werkzeug-akkuvorlagen"
FORMATVERSION = 1

# App-Schlüssel der Akkutypen (wie treiber/*.toml akkutypen[].app) / app keys of battery types
TYP_SCHLUESSEL = {"nicd": AKKU_TYP_NICD, "nimh": AKKU_TYP_NIMH, "liion": AKKU_TYP_LIION, "lipo": AKKU_TYP_LIPO,
                  "li435": AKKU_TYP_LI435, "lifepo4": AKKU_TYP_LIFEPO4, "nizn": AKKU_TYP_NIZN,
                  "blei": AKKU_TYP_BLEI, "agm": AKKU_TYP_AGM,
                  # Mac-App 3.5: für künftige Geräte – kein ALC-Gerät lädt sie, Vorlagen erscheinen dort grau
                  # for future devices – no ALC device charges them, templates are greyed out there
                  "lto": AKKU_TYP_LTO,
                  # naion: nur vorbereiteter Schlüssel, noch keine Vorlagen – Werte erst mit Herstellerblättern
                  # festlegen / prepared key only, no templates yet – set values only with manufacturer sheets
                  "naion": AKKU_TYP_NAION,
                  # Mac-App 0.5.0: SkyRC MC3000 / SkyRC MC3000
                  "eneloop": AKKU_TYP_ENELOOP, "ram": AKKU_TYP_RAM}
TYPEN_OHNE_ALC = ("lto", "naion", "eneloop", "ram")
SCHLUESSEL_VON_TYP = {v: k for k, v in TYP_SCHLUESSEL.items()}
SCHLUESSEL_VON_TYP[AKKU_TYP_NICD_NIMH] = "nimh"

# Klarnamen für Auswahllisten: 4,20-V-Zellen sind „Li-4.2“ (lipo), NICHT Li-4.1
# clear names for selection lists: 4.20 V cells are "Li-4.2" (lipo), NOT Li-4.1
TYP_LANG = {"nicd": "NiCd", "nimh": "NiMH", "liion": "Li-Ion 4,10 V (am Gerät „Li-4.1“, selten)",
            "lipo": "Li-Ion/LiPo 4,20 V (am Gerät „Li-4.2“ – heutige 18650/21700)",
            "li435": "LiHV 4,35 V (am Gerät „Li-4.35“)", "lifepo4": "LiFePO4 3,65 V", "nizn": "NiZn",
            "blei": "Blei (Säure/Gel)", "agm": "Blei AGM/CA",
            "lto": "LTO Lithiumtitanat 2,70–2,80 V (kein ALC-Gerät)",
            "naion": "Natrium-Ionen (vorbereitet, kein ALC-Gerät)"}
LTO_HINWEIS = ("LTO (Lithiumtitanat): Ladeschluß 2,70–2,80 V, Nennspannung 2,3–2,4 V, Entladeschluß 1,5–1,8 V je Zelle. "
               "Kein ALC-Gerät hat dafür ein Ladeverfahren – keinesfalls als Li-Ion, LiPo oder LiFePO4 laden.")
LI_HINWEIS = ("Heutige Li-Ion-Rundzellen (18650, 21700 …) laden auf 4,20 V – am Ladegerät ist das „Li-4.2“ "
              "(LiPo), nicht „Li-4.1“. Li-4.1 nur, wenn das Datenblatt ausdrücklich 4,10 V Ladeschluß nennt.")

# Spannung je Zelle: plausibler Bereich der Nennspannung / plausible nominal voltage per cell
U_ZELLE = {"nicd": (1.1, 1.3), "nimh": (1.1, 1.3), "liion": (3.5, 3.8), "lipo": (3.5, 3.9), "li435": (3.7, 4.0),
           "lifepo4": (3.0, 3.4), "nizn": (1.5, 1.75), "blei": (1.9, 2.2), "agm": (1.9, 2.2),
           "lto": (2.2, 2.5)}
# naion bewußt ohne Bereich – Werte erst mit Herstellerblättern festlegen
# naion deliberately without range – set values only with manufacturer data sheets
# Ladeschluß je Zelle (Soll, Bereich) für die Prüfung / end-of-charge per cell (nominal, range) for checks
U_LADESCHLUSS = {"liion": (4.10, (4.07, 4.13)), "lipo": (4.20, (4.17, 4.23)), "li435": (4.35, (4.32, 4.40)),
                 "lifepo4": (3.65, (3.50, 3.70)), "lto": (2.75, (2.65, 2.85))}
SICHERHEIT = ("datenblatt", "herstellerseite", "händlerangabe", "haendlerangabe", "datenbank", "generisch", "nutzer",
              "import")
# Mac-App 3.4: „datenbank“ = Werte aus einer offenen Zelldatenbank (z. B. ISI/TUM, CC BY 4.0), nicht direkt
# aus dem Datenblatt / values from an open cell database, not directly from the data sheet

# Mac-App 3.4: Blei-Techniken und passender Gerätetyp (Blei bzw. AGM/CA) / lead-acid techniques → device type
# (Zuordnung wie in der Recherche: geflutet/EFB/Gel → Blei; AGM, Ca/Ca, Reinblei-Vlies/TPPL → AGM/CA)
TECHNIK_TYP = {"nass": "blei", "naß": "blei", "efb": "blei", "gel": "blei",
               "nass-ca": "agm", "ca-ca": "agm", "agm": "agm", "tppl": "agm", "reinblei-vlies": "agm"}
TECHNIK_LANG = {"nass": "Naß (geflutet)", "naß": "Naß (geflutet)", "efb": "EFB (Enhanced Flooded)", "gel": "Gel",
                "nass-ca": "Ca/Ca (geflutet, wartungsfrei)", "ca-ca": "Ca/Ca (geflutet, wartungsfrei)",
                "agm": "AGM (Vlies)", "tppl": "Reinblei-Vlies (TPPL)", "reinblei-vlies": "Reinblei-Vlies (TPPL)"}
EINSATZ = ("standby", "zyklisch", "starter", "starter-zyklisch", "allzweck", "heimspeicher")
# Anzeige / display (Mac-App 3.5: heimspeicher)
EINSATZ_LANG = {"standby": "Bereitschaft (Standby, z. B. USV/TK-Anlage)", "zyklisch": "zyklisch",
                "starter": "Starter", "starter-zyklisch": "Starter und zyklisch", "allzweck": "Allzweck",
                "heimspeicher": "Heimspeicher/Wohnmobil (Einzelzelle, nur mit BMS)"}

PFLICHT = ("id", "hersteller", "bezeichnung", "akkutyp", "zellen", "u_nenn_v", "quelle")

# Felder: Name → (Art, Einheit, Anzeige) / fields: name → (kind, unit, label)
FELDER = {
   "id": ("text", "", "Kennung"), "version": ("int", "", "Version"),
   "hersteller": ("text", "", "Hersteller"), "marke": ("text", "", "Marke"), "modell": ("text", "", "Modell"),
   "bezeichnung": ("text", "", "Bezeichnung"), "bauform": ("text", "", "Bauform"), "iec": ("text", "", "IEC"),
   "akkutyp": ("text", "", "Akkutyp"), "technik": ("text", "", "Blei-Technik"), "chemie": ("text", "", "Zellchemie"), "lsd": ("bool", "", "LSD"),
   "zellen": ("int", "", "Zellen"), "u_nenn_v": ("zahl", "V", "Nennspannung"),
   "c_typ_mah": ("zahl", "mAh", "Kapazität typisch"), "c_min_mah": ("zahl", "mAh", "Kapazität mindestens"),
   "i_lad_std_a": ("zahl", "A", "Ladestrom Standard"), "t_lad_std_h": ("zahl", "h", "Ladezeit Standard"),
   "i_lad_max_a": ("zahl", "A", "Ladestrom höchstens"), "u_ladeschluss_v": ("zahl", "V", "Ladeschlußspannung"),
   "u_erhaltung_v": ("zahl", "V", "Erhaltungsladespannung"),
   "i_entl_std_a": ("zahl", "A", "Entladestrom Standard"), "i_entl_max_a": ("zahl", "A", "Dauerentladestrom höchstens"),
   "i_entl_max_bedingung": ("text", "", "Bedingung Dauerentladestrom"),
   "u_entladeschluss_v": ("zahl", "V", "Entladeschlußspannung"), "u_lager_v": ("zahl", "V", "Lagerspannung"),
   "temp_laden_c": ("bereich", "°C", "Temperatur Laden"), "temp_entladen_c": ("bereich", "°C", "Temperatur Entladen"),
   "temp_lager_c": ("bereich", "°C", "Temperatur Lagern"), "zyklen": ("int", "", "Zyklen"),
   "zyklen_bedingung": ("text", "", "Bedingung Zyklen"), "ri_mohm": ("zahl", "mΩ", "Innenwiderstand"),
   "masse_g": ("zahl", "g", "Masse"), "selbstentladung": ("text", "", "Selbstentladung"),
   "lagerhinweis": ("text", "", "Lagerung"), "quelle": ("text", "", "Quelle"),
   "quellen": ("tabelle", "", "Quellen je Feld"), "bedingungen": ("tabelle", "", "Bedingungen je Feld"),
   "stand": ("text", "", "Stand"), "sicherheit": ("text", "", "Herkunft der Werte"),
   # Mac-App 3.4: Erweiterung (Blei-Technik, Einsatz, Temperaturkoeffizient, Kälteprüfstrom, Lizenz je Eintrag)
   "einsatz": ("text", "", "Einsatz"), "c_bedingung": ("text", "", "Bedingung Kapazität"),
   "tk_ladung_mv_k_zelle": ("tk", "mV/K je Zelle", "Temperaturkoeffizient Ladespannung"),
   "tk_erhaltung_mv_k_zelle": ("tk", "mV/K je Zelle", "Temperaturkoeffizient Erhaltungsspannung"),
   "cca_a": ("zahl", "A", "Kälteprüfstrom (EN)"),
   "lizenz": ("text", "", "Lizenz dieses Eintrags"), "namensnennung": ("text", "", "Namensnennung dieses Eintrags"),
   "hinweis": ("text", "", "Hinweis"),
   # Mac-App 3.5.1: weitere Artikelnummern derselben Zelle (Suche) und Datenblatt im privaten Archiv
   # (relativer Pfad, Text oder Liste; nur Information, geöffnet nur mit eingestelltem Basisordner)
   # further article numbers of the same cell (search) and data sheet in the private archive (relative path)
   "alias": ("texte", "", "Weitere Artikelnummern"),
   "datenblatt_archiv": ("pfade", "", "Datenblatt im Archiv"),
   # Mac-App 0.4.0: Strichcodes der Verpackung (EAN-13/EAN-8/UPC/GTIN, Text oder Liste) – zum Scannen
   # barcodes of the packaging (EAN/UPC/GTIN, text or list) – for scanning
   "ean": ("texte", "", "EAN/GTIN (Strichcode)"),
}
CSV_FELDER = [f for f in FELDER if FELDER[f][0] != "tabelle"]


# --------------------------------------------------------------------------- Ordner / folders
def eingebaut_ordner():
   return os.path.join(os.path.dirname(os.path.abspath(__file__)), "akkuvorlagen")


def eigener_ordner():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Akkuvorlagen")


ENDUNG = ".akkuvorlage"                 # Mac-App 3.4: eigene Endung (Inhalt TOML) / own extension (content TOML)
ENDUNGEN = (ENDUNG, ".toml")            # ältere .toml weiter lesbar / older .toml still readable


def ist_vorlagendatei(name):
   n = os.path.basename(name).lower()
   # Mac-App 0.9.2: archivlinks.toml (Zuordnung Original → Archivkopie, siehe archivlinks.py) ist keine Sammlung
   # 0.9.2: archivlinks.toml (mapping original → archived copy, see archivlinks.py) is not a collection
   # Mac-App 0.9.2: ebenso schnellvorlagen.toml (Vorlagen „schnell anlegen“, schnellvorlagen.py) und
   # geraeteunterlagen.toml (Unterlagen und Artikel je Gerät, unterlagen.py) / likewise the quick templates and the
   # per-device documents – they are not collections either
   return not n.startswith(".") and n.endswith(ENDUNGEN) and n not in KEINE_SAMMLUNG


KEINE_SAMMLUNG = ("archivlinks.toml", "schnellvorlagen.toml", "geraeteunterlagen.toml")


def ordner_liste():
   """Liefert die Liste (Ordner, eigen, Herkunft) in der Reihenfolge mitgeliefert < heruntergeladene Sammlung < eigene.
   Returns the list of (folder, own, origin): built-in < downloaded collection < own."""
   from . import sammlungen
   return ((eingebaut_ordner(), False, "eingebaut"), (sammlungen.ordner("Akkuvorlagen"), False, "sammlung"),
           (eigener_ordner(), True, "eigen"))


# --------------------------------------------------------------------------- Prüfen / validation
def _zahl(x):
   return isinstance(x, (int, float)) and not isinstance(x, bool)


def pruefen_vorlage(v):
   """Plausibilitätsprüfung einer Vorlage. Liefert (fehler, hinweise) – Listen von Texten.
   Fehler = Vorlage wird nicht geladen; Hinweise = geladen, aber anzeigen.
   Plausibility check of one template; returns (errors, notes)."""
   f, h = [], []
   if not isinstance(v, dict):
      return ["kein Eintrag"], []
   for p in PFLICHT:
      if p not in v or v[p] in ("", None):
         f.append("Pflichtfeld „%s“ fehlt" % p)
   if "c_typ_mah" not in v and "c_min_mah" not in v:
      # allgemeine Vorlagen (z. B. „LiPo 1S“) dürfen ohne Kapazität sein – sie wird beim Akkutyp eingetragen
      # generic templates may lack a capacity – it is entered in the battery type
      h.append("keine Kapazität angegeben – nach dem Übernehmen beim Akkutyp eintragen")
   i = v.get("id", "")
   if i and not re.match(r"^[a-z0-9][a-z0-9._-]*$", str(i)):
      f.append("id „%s“: nur Kleinbuchstaben, Ziffern, Punkt, Binde- und Unterstrich" % i)
   ver = v.get("version", 1)
   if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
      f.append("version muß eine ganze Zahl ab 1 sein")
   t = v.get("akkutyp")
   if t is not None and t not in TYP_SCHLUESSEL:
      f.append("akkutyp „%s“ unbekannt (erlaubt: %s)" % (t, ", ".join(TYP_SCHLUESSEL)))
   z = v.get("zellen")
   if z is not None and (not isinstance(z, int) or isinstance(z, bool) or not 1 <= z <= 60):
      f.append("zellen muß eine ganze Zahl 1…60 sein")
   for name, (art, _e, _a) in FELDER.items():
      if name not in v:
         continue
      w = v[name]
      if art == "zahl" and not _zahl(w):
         f.append("%s ist keine Zahl" % name)
      elif art == "zahl" and w <= 0 and name not in ("u_lager_v",):
         f.append("%s muß größer als 0 sein (fehlender Wert = Feld weglassen, nie 0)" % name)
      elif art == "tk" and not (_zahl(w) and -10 <= w <= 0):
         f.append("%s muß eine Zahl von −10 bis 0 (mV/K je Zelle) sein" % name)
      elif art == "int" and (not isinstance(w, int) or isinstance(w, bool)):
         f.append("%s ist keine ganze Zahl" % name)
      elif art == "bool" and not isinstance(w, bool):
         f.append("%s muß true oder false sein" % name)
      elif art == "bereich" and not (isinstance(w, list) and len(w) == 2 and all(_zahl(x) for x in w) and w[0] < w[1]):
         f.append("%s muß [von, bis] mit von < bis sein" % name)
      elif art == "tabelle" and not isinstance(w, dict):
         f.append("%s muß eine Tabelle sein" % name)
      elif art == "text" and not isinstance(w, str):
         f.append("%s muß Text sein" % name)
      elif art in ("texte", "pfade") and not (isinstance(w, str) or (isinstance(w, list) and w
                                                                   and all(isinstance(x, str) for x in w))):
         f.append("%s muß Text oder eine Liste von Texten sein" % name)
      elif art == "pfade" and any(x.startswith(("/", "\\")) or ":" in x[:3] or ".." in x.replace("\\", "/").split("/")
                                  for x in ([w] if isinstance(w, str) else w)):
         f.append("%s: nur relative Pfade ohne „..“ (relativ zum Datenblatt-Basisordner)" % name)
   for name in v:
      if name not in FELDER and not name.startswith("x_"):
         h.append("unbekanntes Feld „%s“ (wird übernommen, aber nicht ausgewertet)" % name)
   if f:
      return f, h
   # Plausibilität der Werte / plausibility of values
   uz = v["u_nenn_v"] / v["zellen"]
   lo, hi = U_ZELLE.get(t, (0, 99))
   if t not in U_ZELLE:
      h.append("Akkutyp „%s“ ist nur vorbereitet – Werte erst mit Herstellerblättern festlegen; Spannungen "
               "werden nicht geprüft" % t)
   elif not lo <= uz <= hi:
      h.append("Nennspannung %.2f V je Zelle paßt nicht zu %s (%.2f…%.2f V) – Zellenzahl prüfen" % (uz, t, lo, hi))
   if "c_typ_mah" in v and "c_min_mah" in v and v["c_min_mah"] > v["c_typ_mah"]:
      f.append("c_min_mah ist größer als c_typ_mah")
   if "i_lad_std_a" in v and "i_lad_max_a" in v and v["i_lad_std_a"] > v["i_lad_max_a"] * 1.0001:
      f.append("i_lad_std_a ist größer als i_lad_max_a")
   if "i_entl_std_a" in v and "i_entl_max_a" in v and v["i_entl_std_a"] > v["i_entl_max_a"] * 1.0001:
      f.append("i_entl_std_a ist größer als i_entl_max_a")
   c = kapazitaet_mah(v) / 1000.0
   if c and "i_lad_max_a" in v and v["i_lad_max_a"] > 10 * c:
      h.append("Ladestrom höchstens %.1f A ist mehr als 10 C – Einheit (A) prüfen" % v["i_lad_max_a"])
   if "u_entladeschluss_v" in v and v["u_entladeschluss_v"] > v["u_nenn_v"]:
      f.append("Entladeschlußspannung über der Nennspannung")
   if t in ("liion", "lipo", "li435") and "u_ladeschluss_v" in v:
      uls = v["u_ladeschluss_v"] / v["zellen"]
      soll = {"liion": 4.10, "lipo": 4.20, "li435": 4.35}[t]
      if abs(uls - soll) > 0.03:
         besser = min(("liion", 4.10), ("lipo", 4.20), ("li435", 4.35), key=lambda x: abs(x[1] - uls))[0]
         h.append("Ladeschluß %.2f V je Zelle paßt nicht zu akkutyp „%s“ (%.2f V) – wohl „%s“" % (uls, t, soll, besser))
   if t in ("lifepo4", "lto") and "u_ladeschluss_v" in v:
      uls = v["u_ladeschluss_v"] / v["zellen"]
      lo2, hi2 = U_LADESCHLUSS[t][1]
      if not lo2 <= uls <= hi2:
         h.append("Ladeschluß %.2f V je Zelle paßt nicht zu akkutyp „%s“ (%.2f…%.2f V)" % (uls, t, lo2, hi2))
   tk = v.get("technik")
   if tk:
      if t not in ("blei", "agm"):
         h.append("technik „%s“ ist nur bei Blei-Akkus sinnvoll" % tk)
      elif tk.lower() not in TECHNIK_TYP:
         h.append("technik „%s“ unbekannt (bekannt: %s)" % (tk, ", ".join(sorted(set(TECHNIK_TYP) - {"naß"}))))
      elif TECHNIK_TYP[tk.lower()] != t:
         h.append("technik „%s“ lädt man am Gerät meist als „%s“ (akkutyp %s) – bitte Datenblatt-Ladespannung prüfen"
                  % (tk, "AGM/CA" if TECHNIK_TYP[tk.lower()] == "agm" else "Blei", TECHNIK_TYP[tk.lower()]))
   if v.get("einsatz") and v["einsatz"] not in EINSATZ:
      h.append("einsatz „%s“ unbekannt (bekannt: %s)" % (v["einsatz"], ", ".join(EINSATZ)))
   if v.get("lizenz") and not v.get("namensnennung"):
      f.append("lizenz je Eintrag ohne namensnennung")
   if v.get("sicherheit") and v["sicherheit"] not in SICHERHEIT:
      h.append("sicherheit „%s“ unbekannt" % v["sicherheit"])
   q = v.get("quelle", "")
   if q and not (q.startswith("http://") or q.startswith("https://")) and v.get("sicherheit") == "datenblatt":
      h.append("quelle ist kein Link")
   return f, h


def kapazitaet_mah(v):
   """Nennkapazität für die App: Mindestkapazität (rated), sonst typische. / rated capacity, else typical."""
   return float(v.get("c_min_mah") or v.get("c_typ_mah") or 0)


# --------------------------------------------------------------------------- Lesen / reading
def sammlung_lesen(pfad, eigen=False, text=None):
   """Eine Sammlung lesen. Liefert dict(datei, eigen, kopf, vorlagen[], fehler[], hinweise[]).
   Read one collection; returns dict(file, own, head, templates[], errors[], notes[])."""
   erg = dict(datei=pfad, eigen=eigen, kopf={}, vorlagen=[], fehler=[], hinweise=[])
   try:
      if text is None:
         with open(pfad, "rb") as fh:
            d = tomllib.load(fh)
      else:
         d = tomllib.loads(text)
   except Exception as e:
      erg["fehler"].append("%s: nicht lesbar – %s" % (os.path.basename(pfad), e))
      return erg
   if d.get("format") != FORMAT:
      erg["fehler"].append("%s: format = \"%s\" fehlt" % (os.path.basename(pfad), FORMAT))
      return erg
   if int(d.get("formatversion", 0)) > FORMATVERSION:
      erg["fehler"].append("%s: formatversion %s ist neuer als dieses Programm (%d)" % (
         os.path.basename(pfad), d.get("formatversion"), FORMATVERSION))
      return erg
   erg["kopf"] = {k: w for k, w in d.items() if k != "vorlage"}
   gesehen = set()
   for n, v in enumerate(d.get("vorlage", []), 1):
      f, h = pruefen_vorlage(v)
      wer = "%s, Vorlage %d (%s)" % (os.path.basename(pfad), n, v.get("id", "?") if isinstance(v, dict) else "?")
      if not f and v["id"] in gesehen:
         f = ["id doppelt in derselben Datei"]
      if f:
         erg["fehler"] += ["%s: %s" % (wer, x) for x in f]
         continue
      gesehen.add(v["id"])
      e = dict(v)
      e.setdefault("version", 1)
      e["_datei"] = pfad; e["_eigen"] = eigen; e["_sammlung"] = d.get("sammlung", os.path.basename(pfad))
      if d.get("namensnennung"):
         e["_sammlung_nennung"] = d["namensnennung"]      # Mac-App 3.5: Namensnennung der Sammlung
      e["_hinweise"] = h
      erg["hinweise"] += ["%s: %s" % (wer, x) for x in h]
      erg["vorlagen"].append(e)
   return erg


_CACHE = [None]


def alle(neu_laden=False):
   """Katalog laden: dict(vorlagen={id: eintrag}, reihe=[ids], fehler=[], hinweise=[], sammlungen=[]).
   Eigene Dateien ersetzen gleiche id; Eintrag bekommt _ersetzt (mitgelieferte Fassung) und
   _mitgeliefert_neuer (True, wenn die mitgelieferte version höher ist).
   Load the catalogue; own files replace the same id."""
   if _CACHE[0] is not None and not neu_laden:
      return _CACHE[0]
   kat = dict(vorlagen={}, reihe=[], fehler=[], hinweise=[], sammlungen=[])
   for ordner, eigen, herkunft in ordner_liste():
      if not os.path.isdir(ordner):
         continue
      for n in sorted(os.listdir(ordner)):
         if not ist_vorlagendatei(n):
            continue
         s = sammlung_lesen(os.path.join(ordner, n), eigen)
         s["herkunft"] = herkunft
         kat["sammlungen"].append(s)
         kat["fehler"] += s["fehler"]; kat["hinweise"] += s["hinweise"]
         for e in s["vorlagen"]:
            e["_herkunft"] = herkunft
            alt = kat["vorlagen"].get(e["id"])
            if alt is None:
               kat["reihe"].append(e["id"])
            elif eigen and not alt["_eigen"]:
               e["_ersetzt"] = alt
               e["_mitgeliefert_neuer"] = alt["version"] > e["version"]
            elif alt.get("_herkunft") != herkunft:
               pass                    # Sammlung ersetzt mitgelieferte Fassung / collection replaces built-in
            elif alt["_eigen"] == eigen:
               kat["hinweise"].append("%s: id „%s“ gibt es auch in %s – die spätere Datei gilt" % (
                  os.path.basename(e["_datei"]), e["id"], os.path.basename(alt["_datei"])))
            kat["vorlagen"][e["id"]] = e
   _CACHE[0] = kat
   return kat


def vorlage(kid):
   return alle()["vorlagen"].get(kid)


def suchen(text="", typ=None):
   """Vorlagen, die zum Suchtext (alle Wörter) und Akkutyp-Schlüssel passen.
   Returns the templates that match all words of the search text and the battery type key."""
   kat = alle()
   woerter = [w for w in (text or "").lower().split() if w]
   erg = []
   for kid in kat["reihe"]:
      v = kat["vorlagen"][kid]
      if typ and v["akkutyp"] != typ:
         continue
      heu = " ".join(str(v.get(f, "")) for f in ("id", "hersteller", "marke", "modell", "bezeichnung", "bauform",
                                                  "iec", "chemie", "akkutyp", "technik", "einsatz", "alias")).lower()
      heu += " " + EINSATZ_LANG.get(v.get("einsatz", ""), "").lower()      # Mac-App 3.5: auch „Wohnmobil“ findbar
      if all(w in heu for w in woerter):
         erg.append(v)
   return erg


# --------------------------------------------------------------------------- Gerät / device
def empfohlene_stroeme(v):
   """Geräteunabhängige Vorschläge (A) für Laden/Entladen. / device-independent current suggestions (A).
   Nickel: 0,5 C (−ΔU braucht genug Strom), höchstens i_lad_max_a; Lithium/NiZn: i_lad_std_a, sonst 0,5 C;
   Blei: i_lad_std_a, sonst 0,1 C (höchstens 0,25 C); Entladen: i_entl_std_a, sonst 0,2 C."""
   c = kapazitaet_mah(v) / 1000.0
   t = v["akkutyp"]
   if t in ("nicd", "nimh"):
      il = 0.5 * c
   elif t in ("blei", "agm"):
      il = v.get("i_lad_std_a") or 0.1 * c
      il = min(il, 0.25 * c) if c else il
   else:
      il = v.get("i_lad_std_a") or 0.5 * c
   if v.get("i_lad_max_a"):
      il = min(il, v["i_lad_max_a"])
   ie = v.get("i_entl_std_a") or 0.2 * c
   if v.get("i_entl_max_a"):
      ie = min(ie, v["i_entl_max_a"])
   return round(il, 3), round(ie, 3)


def fuer_geraet(v, b, kanal=1):
   """Vorlage auf ein Gerät (treiberdatei.Beschreibung) abbilden.
   Liefert dict(unterstuetzt, app_typ, code, typname, ilad, ientl, hinweise[]).
   Map a template to a device: device type via the driver's chemistry table, currents capped to limits."""
   t = TYP_SCHLUESSEL[v["akkutyp"]]
   erg = dict(unterstuetzt=False, app_typ=t, code=None, typname="", ilad=0.0, ientl=0.0, hinweise=[])
   chem = "nicd" if v["akkutyp"] == "nicd" else ""
   code = b.typ_nach_app(t, chem)
   if code is None and v["akkutyp"] in ("agm", "blei"):
      # AGM/Blei untereinander ausweichen (z. B. ALC 7000 nur „Blei“) / fall back between AGM and lead
      andere = AKKU_TYP_BLEI if v["akkutyp"] == "agm" else AKKU_TYP_AGM
      code = b.typ_nach_app(andere, "")
      if code is not None:
         erg["hinweise"].append("Gerät hat keinen eigenen Typ %s – lädt als „%s“" % (
            TYP_LANG[v["akkutyp"]], (b.typ_nach_code(code) or {}).get("name", "?")))
   if code is None:
      erg["hinweise"].append("%s kann %s nicht laden" % (b.name, TYP_LANG[v["akkutyp"]]))
      return erg
   bt = b.typ_nach_code(code) or {}
   erg.update(unterstuetzt=True, code=code, typname=bt.get("name", "?"))
   il, ie = empfohlene_stroeme(v)
   c = kapazitaet_mah(v) / 1000.0
   zm = bt.get("zellen_max")
   if isinstance(zm, list):
      zm = zm[kanal - 1] if 0 < kanal <= len(zm) else zm[0]
   if zm and v["zellen"] > int(zm):
      erg["hinweise"].append("%d Zellen – Kanal %d erlaubt höchstens %d" % (v["zellen"], kanal, int(zm)))
      erg["unterstuetzt"] = False
   g = b.grenzen.get(kanal, {})
   for art, wert, gkey, ckey in (("Ladestrom", il, "i_laden", "lade_c_max"), ("Entladestrom", ie, "i_entladen", "entlade_c_max")):
      neu = wert; grund = ""
      if c and bt.get(ckey) and float(bt[ckey]) * c < neu:
         neu = float(bt[ckey]) * c; grund = "Gerät erlaubt für diesen Typ höchstens %s C" % _fz(float(bt[ckey]))
      if g.get(gkey) and float(g[gkey]) < neu:
         neu = float(g[gkey]); grund = "Grenze Kanal %d" % kanal
      if neu < wert - 1e-9:
         erg["hinweise"].append("%s von %s auf %s A gekappt (%s)" % (art, _fz(wert), _fz(round(neu, 3)), grund))
      if art == "Ladestrom":
         erg["ilad"] = round(neu, 3)
      else:
         erg["ientl"] = round(neu, 3)
   return erg


# --------------------------------------------------------------------------- Datenbank / database
def db_werte(v):
   """Werte für eine Zeile der Tabelle vorlagen. / values for a row of table vorlagen."""
   il, ie = empfohlene_stroeme(v)
   bez = v.get("bezeichnung") or v["id"]
   notiz = "Aus dem Akkuvorlagen-Katalog (%s, Fassung %d). Quelle: %s" % (v["id"], v["version"], v.get("quelle", ""))
   return dict(name=bez, akkutyp=TYP_SCHLUESSEL[v["akkutyp"]], zellen=int(v["zellen"]),
               cnenn=round(kapazitaet_mah(v) / 1000.0, 3), ilad=il, ientl=ie,
               hersteller=v.get("hersteller", ""), typbez=v.get("modell", ""), bauform=v.get("bauform", ""),
               chemie=v.get("chemie", ""), lsd=1 if v.get("lsd") else 0, notiz=notiz,
               katalog_id=v["id"], katalog_version=int(v["version"]))


# vom Katalog gepflegte Spalten (Feldvergleich beim Update) / columns maintained by the catalogue
VERGLEICH = (("akkutyp", "Akkutyp"), ("zellen", "Zellen"), ("cnenn", "Nennkapazität (Ah)"), ("ilad", "Ladestrom (A)"),
             ("ientl", "Entladestrom (A)"), ("hersteller", "Hersteller"), ("typbez", "Typbezeichnung"),
             ("bauform", "Bauform"), ("chemie", "Zellchemie"), ("lsd", "LSD"))


def uebernehmen(v):
   """Vorlage als Akkutyp in die Datenbank übernehmen bzw. die vorhandene Zeile mit dieser katalog_id
   liefern. Liefert (vorlagen-id, neu angelegt?). / adopt a template as a battery type."""
   from .akkudb import db
   w = db_werte(v)
   with db() as c:
      r = c.execute("SELECT id FROM vorlagen WHERE katalog_id=? ORDER BY id LIMIT 1", (v["id"],)).fetchone()
      if r:
         return r[0], False
      name = w["name"]
      n = 2
      while c.execute("SELECT 1 FROM vorlagen WHERE name=?", (name,)).fetchone():
         name = "%s (%d)" % (w["name"], n); n += 1
      w["name"] = name
      w["kennung"] = v["id"]
      sp = list(w)
      cur = c.execute("INSERT INTO vorlagen(%s) VALUES(%s)" % (",".join(sp), ",".join("?" * len(sp))),
                      [w[s] for s in sp])
      return cur.lastrowid, True


def aenderungen():
   """Akkutypen aus dem Katalog, deren Katalogfassung gestiegen ist:
   Liste von dict(zeile, vorlage, felder=[(spalte, titel, alt, neu)]).
   Battery types whose catalogue version rose, with field differences."""
   from .akkudb import db
   kat = alle()
   erg = []
   with db() as c:
      rows = c.execute("SELECT * FROM vorlagen WHERE COALESCE(katalog_id,'')<>''").fetchall()
   for r in rows:
      v = kat["vorlagen"].get(r["katalog_id"])
      if v is None or int(v["version"]) <= int(r["katalog_version"] or 0):
         continue
      w = db_werte(v)
      felder = []
      for s, titel in VERGLEICH:
         alt, neu = r[s], w[s]
         if isinstance(neu, float) or isinstance(alt, float):
            gleich = alt is not None and abs(float(alt) - float(neu)) < 1e-6
         else:
            gleich = (alt or "") == (neu or "") if isinstance(neu, str) else alt == neu
         if not gleich:
            felder.append((s, titel, alt, neu))
      erg.append(dict(zeile=r, vorlage=v, felder=felder))
   return erg


def aenderung_uebernehmen(zeile_id, v, spalten=None):
   """Neue Katalogwerte in einen Akkutyp schreiben (nur die genannten Spalten, Std.: alle verglichenen)
   und katalog_version anheben. / write new catalogue values into a battery type."""
   from .akkudb import db
   w = db_werte(v)
   spalten = [s for s, _t in VERGLEICH] if spalten is None else list(spalten)
   with db() as c:
      for s in spalten:
         c.execute("UPDATE vorlagen SET %s=? WHERE id=?" % s, (w[s], zeile_id))
      c.execute("UPDATE vorlagen SET katalog_version=? WHERE id=?", (int(v["version"]), zeile_id))


def aenderung_ablehnen(zeile_id, v):
   """Katalogfassung als gesehen merken, Werte bleiben. / remember the version as seen, keep the values."""
   from .akkudb import db
   with db() as c:
      c.execute("UPDATE vorlagen SET katalog_version=? WHERE id=?", (int(v["version"]), zeile_id))


# --------------------------------------------------------------------------- TOML schreiben / writing TOML
def _toml_wert(w):
   """Einen Python-Wert als TOML-Literal schreiben. / Writes a Python value as a TOML literal."""
   if isinstance(w, bool):
      return "true" if w else "false"
   if isinstance(w, int):
      return str(w)
   if isinstance(w, float):
      t = repr(w)
      return t if ("." in t or "e" in t or "inf" in t or "nan" in t) else t + ".0"
   if isinstance(w, (list, tuple)):
      return "[" + ", ".join(_toml_wert(x) for x in w) + "]"
   if isinstance(w, dict):
      return "{ " + ", ".join("%s = %s" % (_toml_schluessel(k), _toml_wert(x)) for k, x in w.items()) + " }"
   s = str(w).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
   s = "".join(ch if ord(ch) >= 32 else "\\u%04x" % ord(ch) for ch in s)
   return '"%s"' % s


def _toml_schluessel(k):
   return k if re.match(r"^[A-Za-z0-9_-]+$", k) else _toml_wert(k)


def toml_text(vorlagen, sammlung="Eigene Akkuvorlagen", kopf=None):
   """Sammlung als TOML-Text (Austauschformat). / collection as TOML text (exchange format)."""
   z = ["# Akkuvorlagen für „Mathias Akku-Werkzeug“ / battery templates",
        "# Einheiten: V, mAh, A, °C, mΩ, g – fehlender Wert = Feld weglassen (nie 0).", ""]
   k = dict(format=FORMAT, formatversion=FORMATVERSION, sammlung=sammlung,
            stand=datetime.date.today().isoformat())
   for x, w in (kopf or {}).items():
      if x not in ("format", "formatversion"):
         k[x] = w
   for x, w in k.items():
      z.append("%s = %s" % (_toml_schluessel(x), _toml_wert(w)))
   for v in vorlagen:
      z += ["", "[[vorlage]]"]
      reihe = [f for f in FELDER if f in v] + [f for f in v if f not in FELDER and not f.startswith("_")]
      for f in reihe:
         if v.get(f) is None:
            continue
         z.append("%s = %s" % (_toml_schluessel(f), _toml_wert(v[f])))
   return "\n".join(z) + "\n"


def _sauber(v):
   return {k: w for k, w in v.items() if not k.startswith("_")}


def namensnennung(vorlagen, eigene_nennung=""):
   """Lizenz-/Namensnennungs-Kopf für einen Export. Mac-App 3.4: immer CC BY 4.0; stammen Vorlagen aus der
   mitgelieferten oder einer heruntergeladenen Sammlung (oder ersetzen eine daraus), wird diese genannt,
   eigene Vorlagen unter eigene_nennung. / licence head for an export: always CC BY 4.0 with attribution."""
   aus_mitlieferung = any((not v.get("_eigen", True)) or v.get("_ersetzt") for v in vorlagen)
   eigene = any(v.get("_eigen", True) for v in vorlagen)
   namen = []
   if aus_mitlieferung:
      namen.append(NAMENSNENNUNG)
   for v in vorlagen:                  # Mac-App 3.4: Namensnennung je Eintrag (z. B. ISI/TUM) mitgeben
      n = (v.get("namensnennung") or "").strip()
      if n and n not in namen:
         namen.append(n)
   if eigene and eigene_nennung.strip():
      namen.append(eigene_nennung.strip())
   k = {"lizenz": LIZENZ, "namensnennung": "; ".join(namen) or "Ersteller dieser Datei",
        "lizenz_link": LIZENZ_LINK}
   if aus_mitlieferung:
      k["lizenz_hinweis"] = "Enthält Vorlagen aus der Sammlung von „%s“ (%s)." % (NAMENSNENNUNG, LIZENZ)
   return k


def export_toml(vorlagen, pfad, sammlung="Eigene Akkuvorlagen", eigene_nennung=""):
   """Vorlagen als .akkuvorlage (TOML) speichern; ohne passende Endung wird .akkuvorlage angehängt.
   save templates as .akkuvorlage (TOML). Returns the path."""
   if not pfad.lower().endswith(ENDUNGEN):
      pfad += ENDUNG
   with open(pfad, "w", encoding="utf-8") as fh:
      fh.write(toml_text([_sauber(v) for v in vorlagen], sammlung, namensnennung(vorlagen, eigene_nennung)))
   return pfad


export_akkuvorlage = export_toml


def export_csv(vorlagen, pfad):
   """CSV (Semikolon, UTF-8 mit BOM, Spaltennamen = Feldnamen; Bereiche als „von…bis“).
   CSV (semicolon, UTF-8 with BOM, column names = field names; ranges as "from…to")."""
   nn = namensnennung(vorlagen)
   if nn:
      # Namensnennung in einer eigenen Datei neben der CSV (die CSV bleibt einlesbar)
      # attribution in a separate file next to the CSV (keeps the CSV importable)
      with open(os.path.splitext(pfad)[0] + " – Lizenz.txt", "w", encoding="utf-8") as fh:
         fh.write("%s\nLizenz: %s – %s\nNamensnennung: %s\n" % (nn["lizenz_hinweis"], LIZENZ, LIZENZ_LINK, NAMENSNENNUNG))
   with open(pfad, "w", encoding="utf-8-sig", newline="") as fh:
      w = csv.writer(fh, delimiter=";")
      w.writerow(CSV_FELDER)
      for v in vorlagen:
         zeile = []
         for f in CSV_FELDER:
            x = v.get(f)
            if x is None:
               zeile.append("")
            elif isinstance(x, bool):
               zeile.append("ja" if x else "nein")
            elif isinstance(x, list):
               zeile.append("…".join(_csv_zahl(y) for y in x))
            elif isinstance(x, (int, float)):
               zeile.append(_csv_zahl(x))
            else:
               zeile.append(str(x))
         w.writerow(zeile)


def _csv_zahl(x):
   """Zahl für die CSV-Ausgabe ohne überflüssige Nullen. / Formats a number for CSV output without trailing zeros."""
   if isinstance(x, float):
      t = ("%.6f" % x).rstrip("0").rstrip(".")
   else:
      t = str(x)
   return t.replace(".", ",")


# --------------------------------------------------------------------------- Import
def _slug(*teile):
   """Bildet aus den Teilen eine Kennung (klein, Umlaute umschrieben, nur ASCII).
   Builds an id from the parts (lower case, umlauts transcribed, ASCII only)."""
   t = "-".join(str(x) for x in teile if x not in (None, ""))
   t = t.lower()
   for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("µ", "u")):
      t = t.replace(a, b)
   t = re.sub(r"[^a-z0-9._-]+", "-", t).strip("-.")
   return re.sub(r"-{2,}", "-", t) or "vorlage"


def _in_eigenen_ordner(vorlagen, name, kopf=None):
   """Sammlung in den eigenen Ordner schreiben (Name eindeutig) und Katalog neu laden. Liefert den Pfad.
   Writes the collection into the own folder (unique name), reloads the catalogue and returns the path."""
   o = eigener_ordner()
   os.makedirs(o, exist_ok=True)
   basis = _slug(name) or "import"
   pfad = os.path.join(o, basis + ENDUNG)
   n = 2
   while os.path.exists(pfad):
      pfad = os.path.join(o, "%s-%d%s" % (basis, n, ENDUNG)); n += 1
   with open(pfad, "w", encoding="utf-8") as fh:
      fh.write(toml_text(vorlagen, name, kopf))
   alle(neu_laden=True)
   return pfad


def _bericht(vorlagen, fehler, hinweise, pfad=None):
   return dict(vorlagen=vorlagen, fehler=fehler, hinweise=hinweise, pfad=pfad)


def _pruefen_liste(roh, quelle_name):
   """Prüft eine Liste roher Vorlagen; liefert (gültige, Fehler, Hinweise), doppelte ids werden abgewiesen.
   Checks a list of raw templates; returns (valid, errors, hints), duplicate ids are rejected."""
   ok, fehler, hinweise = [], [], []
   ids = set()
   for n, v in enumerate(roh, 1):
      f, h = pruefen_vorlage(v)
      if not f and v["id"] in ids:
         f = ["id doppelt"]
      wer = "%s, Eintrag %d (%s)" % (quelle_name, n, v.get("id", "?"))
      if f:
         fehler += ["%s: %s" % (wer, x) for x in f]
      else:
         ids.add(v["id"]); ok.append(v)
         hinweise += ["%s: %s" % (wer, x) for x in h]
   return ok, fehler, hinweise


def import_toml(pfad, speichern=True):
   """TOML-Sammlung prüfen und in den eigenen Ordner kopieren. / check a TOML collection and copy it."""
   s = sammlung_lesen(pfad, True)
   vorl = [_sauber(v) for v in s["vorlagen"]]
   ziel = None
   if speichern and vorl:
      ziel = _in_eigenen_ordner(vorl, s["kopf"].get("sammlung") or os.path.splitext(os.path.basename(pfad))[0],
                                {k: w for k, w in s["kopf"].items() if k not in ("sammlung", "stand")})
   return _bericht(vorl, s["fehler"], s["hinweise"], ziel)


def _wert_aus_text(f, t):
   """Wandelt einen Text (z. B. aus CSV) passend zur Feldart von f um.
   Converts a text (e.g. from CSV) according to the field type of f."""
   art = FELDER[f][0]
   t = (t or "").strip()
   if t == "":
      return None
   if art == "text":
      return t
   if art == "bool":
      return t.lower() in ("1", "ja", "yes", "true", "wahr", "x")
   if art == "bereich":
      teile = re.split(r"\s*(?:…|\.\.\.|\.\.|;|/|\bbis\b)\s*", t)
      teile = [p for p in teile if p]
      if len(teile) == 2:
         return [_zahl_text(teile[0]), _zahl_text(teile[1])]
      return t
   if art == "int":
      x = _zahl_text(t)
      return int(round(x)) if isinstance(x, float) else x
   return _zahl_text(t)


def _zahl_text(t):
   """Liest eine Zahl in deutscher oder englischer Schreibweise (1.234,5 / 1,234.5).
   Parses a number in German or English notation (1.234,5 / 1,234.5)."""
   s = str(t).strip().replace(" ", "")
   if re.match(r"^-?\d{1,3}(\.\d{3})+,\d+$", s):
      s = s.replace(".", "")
   s = s.replace(",", ".")
   try:
      x = float(s)
   except ValueError:
      return t
   return int(x) if x.is_integer() and "." not in s else x


def import_csv(pfad, speichern=True):
   """CSV (Spaltennamen = Feldnamen, Trenner ; oder ,) prüfen und als eigene Sammlung speichern.
   Fehlt id, wird sie aus Hersteller, Modell/Bezeichnung und Kapazität gebildet; fehlt quelle: „CSV-Import“.
   Checks a CSV file (column names = field names, separator ; or ,) and saves it as an own collection;
   a missing id is built from maker, model and capacity."""
   with open(pfad, "r", encoding="utf-8-sig", newline="") as fh:
      text = fh.read()
   try:
      dialekt = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=";,\t")
      trenner = dialekt.delimiter
   except csv.Error:
      trenner = ";"
   r = csv.DictReader(io.StringIO(text), delimiter=trenner)
   roh, hinweise = [], []
   unbekannt = [s for s in (r.fieldnames or []) if s and s.strip() not in FELDER]
   if unbekannt:
      hinweise.append("Spalten ohne Bedeutung übergangen: " + ", ".join(unbekannt))
   for zeile in r:
      v = {}
      for s, t in zeile.items():
         if s is None:
            continue
         s = s.strip()
         if s in FELDER and FELDER[s][0] != "tabelle":
            w = _wert_aus_text(s, t)
            if w is not None:
               v[s] = w
      if not v:
         continue
      v.setdefault("version", 1)
      v.setdefault("quelle", "CSV-Import " + os.path.basename(pfad))
      v.setdefault("sicherheit", "import")
      if "id" not in v:
         v["id"] = _slug(v.get("hersteller"), v.get("modell") or v.get("bezeichnung"),
                         int(kapazitaet_mah(v)) if kapazitaet_mah(v) else "")
      roh.append(v)
   ok, fehler, h2 = _pruefen_liste(roh, os.path.basename(pfad))
   ziel = _in_eigenen_ordner(ok, os.path.splitext(os.path.basename(pfad))[0]) if (speichern and ok) else None
   return _bericht(ok, fehler, hinweise + h2, ziel)


# ---- ChargeProfessional accu.alc (Java-ObjectOutputStream mit AccuStatic[40])
class JavaLeser(object):
   """Kleiner Leser für Java-Serialisierung (nur was accu.alc braucht: Arrays, Objekte, Strings,
   primitive Felder). / small reader for Java serialization (arrays, objects, strings, primitive fields)."""
   BASIS = 0x7E0000

   def __init__(self, daten):
      # DE: Java-Serialisierungsstrom beginnt mit Magie 0xACED und Version 5; sonst keine accu.alc.
      # EN: a Java serialization stream starts with magic 0xACED and version 5; otherwise it is no accu.alc.
      self.d = daten; self.p = 0; self.handles = []
      if self._lesen(">H") != 0xACED or self._lesen(">H") != 5:
         raise ValueError("keine Java-Serialisierung (ACED 0005 fehlt)")

   def _lesen(self, fmt):
      """Liest Werte nach struct-Format und rückt die Position vor. / Reads values by struct format and advances."""
      n = struct.calcsize(fmt)
      if self.p + n > len(self.d):
         raise ValueError("Datei zu kurz")
      w = struct.unpack_from(fmt, self.d, self.p); self.p += n
      return w[0] if len(w) == 1 else w

   def _utf(self, lang=False):
      """Liest eine (modifizierte) UTF-8-Zeichenkette mit Längenvorsatz. / Reads a length-prefixed UTF-8 string."""
      n = self._lesen(">Q" if lang else ">H")
      b = self.d[self.p:self.p + n]; self.p += n
      return b.decode("utf-8", "replace")

   def _neu(self, obj):
      self.handles.append(obj)
      return len(self.handles) - 1

   def inhalt(self):
      """Liest das nächste Element nach seinem Kennzeichen (TC_NULL, TC_OBJECT, TC_STRING …).
      Reads the next element according to its type code (TC_NULL, TC_OBJECT, TC_STRING …)."""
      tc = self._lesen(">B")
      if tc == 0x70:
         return None
      if tc == 0x71:
         return self.handles[self._lesen(">I") - self.BASIS]
      if tc == 0x74:
         s = self._utf(); self._neu(s); return s
      if tc == 0x7C:
         s = self._utf(True); self._neu(s); return s
      if tc in (0x72, 0x7D):
         self.p -= 1; return self._klasse()
      if tc == 0x73:
         return self._objekt()
      if tc == 0x75:
         return self._array()
      if tc == 0x77:
         n = self._lesen(">B"); self.p += n; return self.inhalt()
      if tc == 0x7A:
         n = self._lesen(">I"); self.p += n; return self.inhalt()
      raise ValueError("unbekanntes Kennzeichen 0x%02X an Stelle %d" % (tc, self.p - 1))

   def _klasse(self):
      """Liest eine Klassenbeschreibung (neu oder als Rückverweis auf ein Handle).
      Reads a class descriptor (new or as a back reference to a handle)."""
      tc = self._lesen(">B")
      if tc == 0x70:
         return None
      if tc == 0x71:
         return self.handles[self._lesen(">I") - self.BASIS]
      if tc != 0x72:
         raise ValueError("Klassenbeschreibung erwartet (0x%02X)" % tc)
      k = dict(name=self._utf(), uid=self._lesen(">q"))
      self._neu(k)
      k["flags"] = self._lesen(">B")
      felder = []
      for _ in range(self._lesen(">H")):
         t = chr(self._lesen(">B")); n = self._utf()
         if t in "[L":
            self.inhalt()
         felder.append((t, n))
      k["felder"] = felder
      while True:                                    # classAnnotation bis TC_ENDBLOCKDATA
         if self.d[self.p] == 0x78:
            self.p += 1; break
         self.inhalt()
      k["super"] = self._klasse()
      return k

   _PRIM = {"B": ">b", "C": ">H", "D": ">d", "F": ">f", "I": ">i", "J": ">q", "S": ">h", "Z": ">?"}

   def _objekt(self):
      """Liest ein Objekt mit den Feldern aller Klassen der Hierarchie als dict.
      Reads an object with the fields of all classes in the hierarchy as a dict."""
      k = self._klasse()
      obj = {"_klasse": k["name"] if k else None}
      self._neu(obj)
      kette = []
      x = k
      while x:
         kette.insert(0, x); x = x.get("super")
      for kl in kette:
         for t, n in kl["felder"]:
            obj[n] = self._lesen(self._PRIM[t]) if t in self._PRIM else self.inhalt()
         if kl["flags"] & 0x01:                      # writeObject: Zusatzdaten bis TC_ENDBLOCKDATA
            while self.d[self.p] != 0x78:
               self.inhalt()
            self.p += 1
      return obj

   def _array(self):
      """Liest ein Java-Array (primitive Werte oder Objekte) als Liste. / Reads a Java array as a list."""
      k = self._klasse()
      liste = []
      self._neu(liste)
      n = self._lesen(">i")
      t = k["name"][1] if k and len(k["name"]) > 1 else "L"
      for _ in range(n):
         liste.append(self._lesen(self._PRIM[t]) if t in self._PRIM else self.inhalt())
      return liste


# Gerätecodes von ChargeProfessional (ALC 8500-2) → App-Schlüssel – aus der Treiberdatei
def _cp_typen():
   """Zuordnung der ChargeProfessional-Typcodes aus der Treiberdatei. / Type code map from the driver file."""
   try:
      from . import treiberdatei
      b = treiberdatei.beschreibung("alc8500-2")
      return {int(t["code"]): t["app"] for t in b.akkutypen}
   except Exception:
      return {0: "nicd", 1: "nimh", 2: "liion", 3: "lipo", 4: "blei", 5: "lifepo4", 6: "li435", 7: "nizn", 8: "agm"}


def import_accu_alc(pfad, speichern=True):
   """ChargeProfessional-Datenbankdatei accu.alc lesen (40 Plätze: Name, Typ, Zellen, Ströme, Kapazität).
   Ergebnis: „Vorlagen ohne Datenblatt“ (sicherheit = import).
   Reads ChargeProfessional's accu.alc database (40 slots); the result is templates without a data sheet."""
   with open(pfad, "rb") as fh:
      daten = fh.read()
   try:
      wurzel = JavaLeser(daten).inhalt()
   except Exception as e:
      return _bericht([], ["%s: nicht lesbar – %s" % (os.path.basename(pfad), e)], [])
   if isinstance(wurzel, dict):
      wurzel = [wurzel]
   if not isinstance(wurzel, list):
      return _bericht([], ["%s: kein AccuStatic-Feld gefunden" % os.path.basename(pfad)], [])
   typen = _cp_typen()
   roh, hinweise = [], []
   for i, o in enumerate(wurzel):
      if not isinstance(o, dict):
         continue
      name = (o.get("name") or "").strip()
      kap = (o.get("capacity") or 0) / 10000.0
      if not name or name.strip("-") == "" or kap <= 0:
         continue
      app = typen.get(int(o.get("type", -1)))
      if app is None or app == "nicd_nimh":
         hinweise.append("Platz %d (%s): Akkutyp %s unbekannt – übergangen" % (i + 1, name, o.get("type")))
         continue
      zellen = int(o.get("cells") or 1)
      u = dict_akku_spannung[TYP_SCHLUESSEL[app]] * zellen
      platz = int(o.get("alcNr", i) if o.get("alcNr") is not None else i)
      v = dict(id=_slug("cp", platz + 1 if platz < 40 else platz, name), version=1, hersteller="(ChargeProfessional)",
               bezeichnung=name, akkutyp=app, zellen=zellen, u_nenn_v=round(u, 2), c_typ_mah=round(kap, 1),
               quelle="ChargeProfessional accu.alc (%s)" % os.path.basename(pfad), sicherheit="import",
               hinweis="Aus einem ChargeProfessional-Datenbankplatz – keine Datenblattwerte.")
      if o.get("chargeCurrent"):
         v["i_lad_std_a"] = round(o["chargeCurrent"] / 10000.0, 4)
      if o.get("dischargeCurrent"):
         v["i_entl_std_a"] = round(o["dischargeCurrent"] / 10000.0, 4)
      roh.append(v)
   ok, fehler, h2 = _pruefen_liste(roh, os.path.basename(pfad))
   ziel = _in_eigenen_ordner(ok, "ChargeProfessional " + os.path.splitext(os.path.basename(pfad))[0]) if (speichern and ok) else None
   return _bericht(ok, fehler, hinweise + h2, ziel)


# ---- ISI/TUM Battery Cell Database (XLSX, CC BY 4.0) – optional, Datei wird nicht mitgeliefert
ISI_LIZENZ = ("Battery Cell Database, Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM (Zenodo 10604027, alle "
              "Fassungen), CC BY 4.0 – https://doi.org/10.5281/zenodo.10604027")
ISI_NENNUNG = "Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM, Battery Cell Database (Zenodo 10.5281/zenodo.10604027)"
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def xlsx_lesen(pfad):
   """Erstes Blatt einer XLSX als Liste von Zeilen (Texte/Zahlen), ohne Zusatzbibliothek.
   First sheet of an XLSX as a list of rows, without extra libraries."""
   with zipfile.ZipFile(pfad) as z:
      geteilt = []
      if "xl/sharedStrings.xml" in z.namelist():
         for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(_NS + "si"):
            geteilt.append("".join(t.text or "" for t in si.iter(_NS + "t")))
      blaetter = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
      if not blaetter:
         raise ValueError("kein Tabellenblatt")
      blatt = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in blaetter else blaetter[0]
      zeilen = []
      for row in ET.fromstring(z.read(blatt)).iter(_NS + "row"):
         z_ = {}
         for c in row.iter(_NS + "c"):
            ref = c.get("r", "")
            spalte = 0
            for ch in re.match(r"[A-Z]*", ref).group(0):
               spalte = spalte * 26 + ord(ch) - 64
            t = c.get("t")
            vv = c.find(_NS + "v")
            if t == "s" and vv is not None:
               w = geteilt[int(vv.text)]
            elif t == "inlineStr":
               w = "".join(x.text or "" for x in c.iter(_NS + "t"))
            elif vv is not None and vv.text is not None:
               w = _zahl_text(vv.text)
            else:
               w = ""
            z_[spalte - 1 if spalte else len(z_)] = w
         if z_:
            zeilen.append([z_.get(i, "") for i in range(max(z_) + 1)])
      return zeilen


def _norm(s):
   return re.sub(r"[^a-z0-9]", "", str(s).lower())


# Feld → Kandidaten (normierte Spaltennamen, erste passende gilt) / field → candidate columns
_ISI_SPALTEN = {
   "hersteller": ("company", "manufacturer"), "chemie": ("chemistry",), "chemie_detail": ("chemistrydetail",),
   "format": ("cellformat", "format"), "ocv_v": ("ocvvolt", "ocv"),
   "durchmesser_mm": ("diametermm", "diameter"), "hoehe_mm": ("thicknessheightmm", "thicknessheight"),
   "modell": ("productnumber", "product", "model"), "zyklen": ("cyclelife",),
   "c_typ_mah": ("capacityah", "capacity"), "u_nenn_v": ("nomvoltage", "nominalvoltage", "nomvoltagev"),
   "u_entladeschluss_v": ("cutoffvoltage", "cutoffvoltagev"),
   "i_entl_std_a": ("dischargestandarda", "dischargestandard"),
   "i_entl_max_a": ("dischargemaxconstanta", "dischargemaxconstant"),
   "i_lad_std_a": ("chargestandarda", "chargestandard"), "i_lad_max_a": ("chargemaxconstanta", "chargemaxconstant"),
   "masse_g": ("weightg", "weight"), "quelle": ("datasheet",), "hinweis": ("notes",),
}
# Mac-App 3.5: übliche Rundzellen (Ø, Länge in mm) für die Bauform / common round cells for the form factor
_RUNDZELLEN = ((14, 50), (18, 35), (18, 49), (18, 65), (20, 65), (20, 70), (21, 70), (26, 65), (26, 70), (32, 60),
               (32, 65), (32, 70), (33, 140), (34, 48), (34, 57), (37, 57), (38, 120), (38, 140), (40, 152), (66, 160))
_LI_CHEMIE = ("nmc", "nca", "lco", "lmo", "ncm", "li-ion", "liion", "nmca", "ni-rich", "nirich", "lnmo")


def isi_bauform(fmt, durchmesser, hoehe, modell=""):
   """Bauform aus Zellformat, Durchmesser und Höhe (z. B. 18650, 21700, Pouch, Prismatisch).
   form factor from cell format, diameter and height."""
   f = str(fmt or "").strip().lower()
   if f.startswith("prism"):
      return "Prismatisch"
   if f.startswith("pouch"):
      return "Pouch"
   m = re.search(r"(?<!\d)(14500|18350|18490|18650|20650|20700|21700|26650|26700|32600|32650|32700|33140|38120|38140|"
                 r"40152|66160)(?!\d)", str(modell or ""))
   if m:
      return m.group(1)
   if _zahl(durchmesser) and _zahl(hoehe) and durchmesser > 0 and hoehe > 0:
      for sd, sh in _RUNDZELLEN:
         if int(durchmesser) == sd and abs(hoehe - sh) <= 5.5:
            return "%d%d0" % (sd, sh) if sh < 100 else "%d%d" % (sd, sh)
      return "Rund %s × %s mm" % (_fz(float(durchmesser)), _fz(float(hoehe)))
   return "Rundzelle" if f.startswith("cyl") else (str(fmt).strip() if fmt else "")


def isi_akkutyp(chemie, detail, ocv):
   """(akkutyp, Ladeschluß, Hinweis) nach Zellchemie und Ladeschluß (Spalte OCV_Volt der ISI/TUM-Tabelle =
   Ladeschluß); im Zweifel der niedrigere Typ, damit nicht überladen wird. None = nicht abbildbar.
   (type, end-of-charge, note) by chemistry and end-of-charge voltage; when in doubt the lower type."""
   c = ("%s %s" % (chemie or "", detail or "")).lower()
   o = float(ocv) if _zahl(ocv) and ocv > 0 else None
   if "lto" in c or "titan" in c or (o is not None and o <= 2.9):
      u = o if o is not None and 2.6 <= o <= 2.85 else 2.7
      return "lto", u, "LTO: Ladeschluß %s V – kein ALC-Gerät hat dafür ein Ladeverfahren." % _fz(u)
   if "lfp" in c or "lifepo" in c:
      hin = ""
      if o is not None and abs(o - 3.65) > 0.01:
         hin = "Tabelle nennt %s V Ladeschluß – als LiFePO4 mit 3,65 V eingeordnet." % _fz(o)
      return "lifepo4", 3.65, hin
   if any(x in c for x in ("natrium", "sodium", "na-ion", "naion", "sib")):
      return None, None, "Natrium-Ionen-Zelle – Akkutyp nur vorbereitet"
   li = any(x in c for x in _LI_CHEMIE)
   if not li and not (o is not None and 4.05 <= o <= 4.5):
      return None, None, "Zellchemie „%s“ nicht abbildbar" % (chemie or "?")
   zusatz = "" if li else "Zellchemie nicht angegeben – nach Ladeschluß als Li-Ion eingeordnet. "
   if o is None:
      return "liion", 4.10, zusatz + ("Ladeschluß in der Tabelle nicht angegeben – vorsichtshalber Li-4.1 (4,10 V); "
                                      "laut Datenblatt meist 4,20 V (dann Akkutyp „lipo“).")
   if o < 4.05 or o > 4.5:
      return None, None, "Ladeschluß %s V für Li-Ion unplausibel" % _fz(o)
   if o < 4.195:
      return "liion", min(o, 4.10), zusatz + (("Ladeschluß laut Tabelle %s V – als Li-4.1 (4,10 V) eingeordnet, "
                                               "damit nicht überladen wird." % _fz(o)) if o > 4.105 else "")
   if o < 4.345:
      return "lipo", min(o, 4.20), zusatz + (("Ladeschluß laut Tabelle %s V – als Li-4.2 (4,20 V) eingeordnet."
                                              % _fz(o)) if o > 4.205 else "")
   return "li435", min(o, 4.35), zusatz + (("Ladeschluß laut Tabelle %s V – als Li-4.35 eingeordnet." % _fz(o))
                                           if o > 4.355 else "")


def import_isi_xlsx(pfad, speichern=True):
   """ISI/TUM-Zelldatenbank (XLSX) als eigene Sammlung übernehmen. Mac-App 3.5: Akkutyp nach Ladeschluß
   (Spalte OCV_Volt) – 4,10 → Li-4.1, 4,20 → Li-4.2, 4,35 → Li-4.35, LFP → LiFePO4, 2,7–2,8 → LTO; im Zweifel
   der niedrigere. „Ni-Rich“ wird mit Chemistry_Detail (NMC/NCA) gelesen; Natrium u. ä. werden übergangen.
   sicherheit = "datenbank", Bauform aus Durchmesser/Höhe. Lizenz CC BY 4.0 (Namensnennung im Kopf der Sammlung
   und je Vorlage). / import the ISI/TUM cell database; type by end-of-charge voltage, lower when in doubt."""
   try:
      zeilen = xlsx_lesen(pfad)
   except Exception as e:
      return _bericht([], ["%s: nicht lesbar – %s" % (os.path.basename(pfad), e)], [])
   if not zeilen:
      return _bericht([], ["%s: leer" % os.path.basename(pfad)], [])
   kopf = [_norm(x) for x in zeilen[0]]
   index = {}
   for feld, kand in _ISI_SPALTEN.items():
      for k in kand:
         treffer = [i for i, h in enumerate(kopf) if h == k] or [i for i, h in enumerate(kopf) if h.startswith(k)
                                                                   and not h.endswith("c")]
         if treffer:
            index[feld] = treffer[0]; break
   if "hersteller" not in index or "c_typ_mah" not in index:
      return _bericht([], ["%s: Spalten Company/Capacity nicht gefunden – keine ISI/TUM-Tabelle?" % os.path.basename(pfad)], [])
   roh, hinweise = [], []
   uebergangen = 0
   for n, z in enumerate(zeilen[1:], 2):
      def w(f):
         """Zellwert der Spalte f in dieser Zeile (leer, wenn nicht vorhanden). / Cell value of column f in this row."""
         i = index.get(f)
         x = z[i] if i is not None and i < len(z) else ""
         if isinstance(x, str):
            x = x.replace("\xa0", " ").strip()
         return None if x in ("", None, "-", "n/a", "NA", "not defined", "not available", "not applicable", "x",
                              "(x)") else x
      # Mac-App 3.5: Chemistry_Detail mitlesen („Ni-Rich“ + NMC/NCA), Akkutyp nach Ladeschluß (OCV_Volt),
      # im Zweifel der niedrigere / read Chemistry_Detail too, type by end-of-charge voltage, lower when in doubt
      chem, detail = str(w("chemie") or "").strip(), str(w("chemie_detail") or "").strip()
      typ, uls, typ_hinweis = isi_akkutyp(chem, detail, w("ocv_v"))
      if typ is None:
         uebergangen += 1; continue
      uz = {"lifepo4": 3.2, "lto": 2.3}.get(typ, 3.6)
      if typ == "lto":
         chemie = "LTO (Lithiumtitanat-Anode)"
      elif typ == "lifepo4":
         chemie = "LiFePO4"
      else:
         kath = detail if detail and detail.lower() not in ("not defined", "-") else chem
         chemie = "Li-Ion (%s)" % ({"ni-rich": "Ni-reich", "not defined": "Kathode nicht angegeben"}.get(
            kath.lower(), kath) or "Kathode nicht angegeben")
      v = dict(version=1, akkutyp=typ, zellen=1, sicherheit="datenbank", chemie=chemie, u_ladeschluss_v=uls)
      bf = isi_bauform(w("format"), w("durchmesser_mm"), w("hoehe_mm"), w("modell"))
      if bf:
         v["bauform"] = bf
      for f in ("hersteller", "modell", "hinweis"):
         if w(f) is not None:
            v[f] = str(w(f)).strip()
      for f in ("u_nenn_v", "u_entladeschluss_v", "i_entl_std_a", "i_entl_max_a", "i_lad_std_a", "i_lad_max_a", "masse_g"):
         x = w(f)
         if isinstance(x, (int, float)) and x > 0:
            v[f] = float(x)
      if "masse_g" in v and "kg" in kopf[index["masse_g"]]:
         v["masse_g"] = round(v["masse_g"] * 1000.0, 1)
      x = w("c_typ_mah")
      if isinstance(x, (int, float)) and x > 0:
         v["c_typ_mah"] = round(float(x) * 1000.0, 1)
      x = w("zyklen")
      if isinstance(x, (int, float)) and x > 0:
         v["zyklen"] = int(x)
      v.setdefault("u_nenn_v", uz)
      q = w("quelle")
      v["quelle"] = str(q).strip() if q and str(q).startswith("http") else "https://doi.org/10.5281/zenodo.10604027"
      v["bezeichnung"] = " ".join(x for x in (v.get("hersteller", ""), v.get("modell", ""), v.get("bauform", "")) if x)
      v["hinweis"] = ((v.get("hinweis", "") + " · ") if v.get("hinweis") else "") + "Quelle der Zeile: " + ISI_LIZENZ
      if typ_hinweis:
         v["hinweis"] += " · " + typ_hinweis
      v["lizenz"] = "CC BY 4.0"; v["namensnennung"] = ISI_NENNUNG
      v["id"] = _slug("isi", v.get("hersteller"), v.get("modell") or v.get("bauform"), int(v.get("c_typ_mah", 0)))
      roh.append(v)
   if uebergangen:
      hinweise.append("%d Zeilen übergangen (Zellchemie bzw. Ladeschluß nicht abbildbar, z. B. Natrium)" % uebergangen)
   # doppelte ids eindeutig machen / make duplicate ids unique
   gesehen = {}
   for v in roh:
      if v["id"] in gesehen:
         gesehen[v["id"]] += 1; v["id"] = "%s-%d" % (v["id"], gesehen[v["id"]])
      else:
         gesehen[v["id"]] = 1
   ok, fehler, h2 = _pruefen_liste(roh, os.path.basename(pfad))
   ziel = _in_eigenen_ordner(ok, "ISI-TUM Zelldatenbank", {"lizenz": ISI_LIZENZ}) if (speichern and ok) else None
   return _bericht(ok, fehler, hinweise + h2, ziel)


# --------------------------------------------------------------------------- Anzeige / display
def _fmt(f, w):
   """Feldwert für die Anzeige mit Einheit aufbereiten. / Formats a field value with its unit for display."""
   art, einheit, _ = FELDER.get(f, ("text", "", f))
   if isinstance(w, bool):
      return "ja" if w else "nein"
   if isinstance(w, list) and w and all(isinstance(x, str) for x in w):
      return "; ".join(w)
   if isinstance(w, list):
      return "%s … %s %s" % (_fz(w[0]), _fz(w[1]), einheit)
   if isinstance(w, (int, float)):
      return ("%s %s" % (_fz(w), einheit)).strip()
   if isinstance(w, dict):
      return "; ".join("%s: %s" % (k, x) for k, x in w.items())
   return str(w)


def _fz(x):
   """Zahl mit deutschem Komma für die Anzeige. / Number with a German decimal comma for display."""
   if isinstance(x, float):
      return ("%.4f" % x).rstrip("0").rstrip(".").replace(".", ",")
   return str(x)


def _esc(t):
   return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --------------------------------------------------------------------------- Datenblatt-Archiv (Mac-App 3.5.1)
def datenblatt_basis():
   """Eingestellter Basisordner des Datenblatt-Archivs ('' = ab Werk aus).
   Returns the configured base folder of the data sheet archive ('' = off by default)."""
   try:
      from .alcconfig import ALCCONFIG
      b = ALCCONFIG.get("pyalc7t", "datenblatt_basisordner", "") or ""
   except Exception:
      b = ""
   return str(b).strip()


def datenblatt_dateien(v, basis=None):
   """[(relativer Pfad, absoluter Pfad oder None, vorhanden)] zu datenblatt_archiv. Ohne Basisordner nichts
   auflösen; der Pfad muß innerhalb des Basisordners bleiben. Kein Netz, nur Dateisystem lesen.
   [(relative path, absolute path or None, exists)]; stays inside the base folder; no network."""
   w = v.get("datenblatt_archiv")
   if not w:
      return []
   liste = [w] if isinstance(w, str) else [x for x in w if isinstance(x, str)]
   basis = datenblatt_basis() if basis is None else basis
   erg = []
   wurzel = os.path.realpath(basis) if basis and os.path.isdir(basis) else None
   for rel in liste:
      ab = None
      if wurzel:
         kand = os.path.realpath(os.path.join(wurzel, *rel.replace("\\", "/").split("/")))
         if kand.startswith(wurzel + os.sep) and os.path.isfile(kand):
            ab = kand
      erg.append((rel, ab, ab is not None))
   return erg


def datenblatt_html(v):
   """HTML-Zeilen „Datenblatt im Archiv“ – mit file://-Link nur, wenn der Basisordner gesetzt und die Datei
   da ist. / HTML lines; file:// link only when the base folder is set and the file exists."""
   d = datenblatt_dateien(v)
   if not d:
      return []
   from urllib.parse import quote
   teile = []
   for rel, ab, da in d:
      if da:
         teile.append("<a href='file://%s'>%s</a>" % (_esc(quote(ab)), _esc(os.path.basename(rel))))
      else:
         teile.append(_esc(rel))
   zus = "" if any(x[2] for x in d) else (" <span style='color:gray'>(Basisordner in den Einstellungen nicht gesetzt "
                                          "oder nicht erreichbar)</span>" if not datenblatt_basis() else
                                          " <span style='color:gray'>(im Basisordner nicht gefunden)</span>")
   return ["<p style='color:gray'>Datenblatt im Archiv: %s%s</p>" % ("<br>".join(teile), zus)]


def html(v, geraete=None):
   """Einzelheiten einer Vorlage als HTML (Links nur als Text bzw. anklickbar – geöffnet wird erst auf Klick).
   Details of a template as HTML."""
   z = ["<h3>%s</h3>" % _esc(v.get("bezeichnung", v["id"]))]
   herk = {"datenblatt": "✓ Datenblatt", "herstellerseite": "✓ Herstellerseite", "generisch": "allgemeine Werte",
           "datenbank": "Zelldatenbank (nicht direkt vom Datenblatt)",
           "import": "importiert (kein Datenblatt)", "nutzer": "eigene Angabe"}.get(v.get("sicherheit"), v.get("sicherheit", ""))
   z.append("<p><b>%s</b> · %s · Sammlung: %s%s</p>" % (
      _esc(TYP_LANG[v["akkutyp"]]), _esc(herk), _esc(v.get("_sammlung", "")),
      " (eigene Datei)" if v.get("_eigen") else ""))
   if v.get("_mitgeliefert_neuer"):
      z.append("<p style='color:#b60'>Die mitgelieferte Fassung (%d) ist neuer als die eigene (%d).</p>" % (
         v["_ersetzt"]["version"], v["version"]))
   elif v.get("_ersetzt"):
      z.append("<p style='color:gray'>Ersetzt die mitgelieferte Vorlage gleicher Kennung.</p>")
   if v["akkutyp"] in ("liion", "lipo", "li435"):
      z.append("<p style='color:#b60'>%s</p>" % _esc(LI_HINWEIS))
   if v["akkutyp"] == "lto":
      z.append("<p style='color:#c22'>%s</p>" % _esc(LTO_HINWEIS))
   if not v.get("_eigen"):
      z.append("<p style='color:gray'>Mitgelieferte Sammlung: %s, Namensnennung „%s“.</p>" % (
         LIZENZ, _esc(v.get("_sammlung_nennung") or NAMENSNENNUNG)))
   z.append("<table cellspacing=2>")
   bed = v.get("bedingungen", {}) if isinstance(v.get("bedingungen"), dict) else {}
   for f, (art, _e, titel) in FELDER.items():
      if f in ("bezeichnung", "quellen", "bedingungen", "hinweis", "quelle", "datenblatt_archiv") or f not in v:
         continue
      zus = ""
      if f in bed:
         zus = " <span style='color:gray'>(%s)</span>" % _esc(bed[f])
      if f == "i_entl_max_a" and v.get("i_entl_max_bedingung"):
         zus = " <span style='color:gray'>(%s)</span>" % _esc(v["i_entl_max_bedingung"])
      if f == "zyklen" and v.get("zyklen_bedingung"):
         zus = " <span style='color:gray'>(%s)</span>" % _esc(v["zyklen_bedingung"])
      if f in ("zyklen_bedingung", "i_entl_max_bedingung"):
         continue
      wert = EINSATZ_LANG.get(v[f], v[f]) if f == "einsatz" else _fmt(f, v[f])
      z.append("<tr><td style='color:gray'>%s</td><td>%s%s</td></tr>" % (_esc(titel), _esc(wert), zus))
   z.append("</table>")
   if v.get("lizenz"):
      z.append("<p style='color:gray'>Dieser Eintrag: %s, Namensnennung „%s“.</p>" % (_esc(v["lizenz"]), _esc(v.get("namensnennung", ""))))
   for t in tk_hinweise(v):
      z.append("<p style='color:#36c'>%s</p>" % _esc(t))
   if v.get("hinweis"):
      z.append("<p><i>%s</i></p>" % _esc(v["hinweis"]))
   q = v.get("quelle", "")
   # Mac-App 0.9.2: neben dem Original die Archivkopie (archive.org), falls zugeordnet (archivlinks.toml)
   # 0.9.2: next to the original the archived copy (archive.org), if mapped
   from . import archivlinks as ARL
   if q:
      z.append("<p>Quelle: %s</p>" % ARL.link_html(q))   # 0.9.2: unklarer Zugang nur als Text / unclear: text
   z += datenblatt_html(v)
   if isinstance(v.get("quellen"), dict) and v["quellen"]:
      # Mac-App 3.5: nur echte Links anklickbar, Text (z. B. „generisch nach Chemie“) als Text
      # only real links clickable, plain text stays text
      z.append("<p style='color:gray'>Abweichende Quellen: %s</p>" % "<br>".join(
         ("%s: <a href='%s'>%s</a>%s" % (_esc(k), _esc(u), _esc(u), ARL.html_zusatz(u)))
         if str(u).startswith(("http://", "https://"))
         else "%s: %s" % (_esc(k), _esc(u)) for k, u in v["quellen"].items()))
   for b in (geraete or []):
      try:
         e = fuer_geraet(v, b)
      except Exception:
         continue
      if e["code"] is None:
         z.append("<p><b>%s:</b> <span style='color:#c22'>%s</span></p>" % (_esc(b.name), _esc("; ".join(e["hinweise"]))))
      else:
         z.append("<p><b>%s:</b> Akkutyp „%s“, Laden %s A, Entladen %s A%s</p>" % (
            _esc(b.name), _esc(e["typname"]), _fz(e["ilad"]), _fz(e["ientl"]),
            (" <span style='color:gray'>– %s</span>" % _esc("; ".join(e["hinweise"]))) if e["hinweise"] else ""))
   for h in v.get("_hinweise", []):
      z.append("<p style='color:#b60'>Prüfhinweis: %s</p>" % _esc(h))
   return "\n".join(z)


# --------------------------------------------------------------------------- Oberfläche / UI
def tk_hinweise(v):
   """Hinweis zum Temperaturkoeffizienten (nur Anzeige – das Ladegerät berücksichtigt ihn nicht).
   note on the temperature coefficient (display only – the charger does not use it)."""
   erg = []
   z = v.get("zellen") or 1
   for f, uf, was in (("tk_ladung_mv_k_zelle", "u_ladeschluss_v", "Ladeschlußspannung"),
                      ("tk_erhaltung_mv_k_zelle", "u_erhaltung_v", "Erhaltungsspannung")):
      tk = v.get(f)
      if not _zahl(tk) or not tk:
         continue
      d10 = -tk * z * 10 / 1000.0
      t = "%s: %s mV/K je Zelle – je 10 °C kälter etwa %s V mehr, je 10 °C wärmer %s V weniger" % (
         was, _fz(float(tk)), _fz(round(d10, 3)), _fz(round(d10, 3)))
      if _zahl(v.get(uf)):
         t += " (Datenblattwert %s V gilt bei der Bezugstemperatur, siehe Hinweis)" % _fz(v[uf])
      erg.append(t + ". Das Ladegerät gleicht das nicht aus.")
   return erg


def geraete_status(v, geraete):
   """(irgendwo ladbar, Hinweise) über alle Kanäle der Geräte – zum Ausgrauen in der Liste.
   (loadable anywhere, notes) over all channels of the devices – for greying out in the list."""
   if not geraete:
      return True, []
   ok, hinw = False, []
   for b in geraete:
      gut = False; letzte = []
      for k in range(1, b.kanaele + 1):
         try:
            e = fuer_geraet(v, b, k)
         except Exception:
            continue
         if e["unterstuetzt"]:
            gut = True; break
         letzte = e["hinweise"]
      if gut:
         ok = True
      else:
         hinw.append("%s: %s" % (b.name, "; ".join(letzte) or "nicht ladbar"))
   return ok, hinw


def _qt():
   from PySide6 import QtCore, QtWidgets, QtGui
   return QtCore, QtWidgets, QtGui


def _geraete_beschreibungen():
   """Treiberbeschreibungen der eingerichteten Geräte (sonst ALC 7000 und ALC 8500-2). / configured devices."""
   from . import treiberdatei
   erg = []
   try:
      from .akkudb import _ALC
      alc = _ALC[0]
      for g in getattr(alc, "geraete", []) or []:
         b = getattr(getattr(g, "commobject", None), "b", None) or treiberdatei.beschreibung(getattr(g, "modell", ""))
         if b is not None and b not in erg:
            erg.append(b)
   except Exception:
      pass
   if not erg:
      erg = [b for b in (treiberdatei.beschreibung("alc7000"), treiberdatei.beschreibung("alc8500-2")) if b]
   return erg


def KatalogDialog(parent=None):
   """Baut den Dialog des Akkuvorlagen-Katalogs (Suchen, Übernehmen, Import/Export, Teilen).
   Builds the battery template catalogue dialog (search, apply, import/export, share)."""
   QtCore, QtWidgets, QtGui = _qt()

   class _Dlg(QtWidgets.QDialog):
      """Katalog-Fenster mit Liste und Datenblatt-Ansicht. / Catalogue window with list and data sheet view."""
      def __init__(self):
         # DE: Fenster, Filter, Liste, Infobereich und Knöpfe aufbauen.
         # EN: builds the window, filters, list, info area and buttons.
         super().__init__(parent)
         self.setWindowTitle("Akkuvorlagen-Katalog")
         self.resize(1100, 700)
         lay = QtWidgets.QVBoxLayout(self)
         oben = QtWidgets.QHBoxLayout()
         self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText("Suchen: Hersteller, Modell, Bauform, IEC …")
         self.suche.setClearButtonEnabled(True); self.suche.textChanged.connect(self.fuellen)
         self.typ = QtWidgets.QComboBox(); self.typ.addItem("alle Akkutypen", None)
         for k, n in TYP_LANG.items():
            self.typ.addItem(n, k)
         self.typ.currentIndexChanged.connect(self.fuellen)
         oben.addWidget(self.suche, 2); oben.addWidget(self.typ, 1)
         lay.addLayout(oben)
         li = QtWidgets.QLabel(LI_HINWEIS); li.setWordWrap(True); li.setStyleSheet("color:#b60")
         lay.addWidget(li)
         split = QtWidgets.QSplitter()
         self.liste = QtWidgets.QTreeWidget()
         self.liste.setHeaderLabels(["Bezeichnung", "Hersteller", "Akkutyp", "Bauform", "Kapazität", "Herkunft", "Sammlung"])
         self.liste.setRootIsDecorated(False); self.liste.setSortingEnabled(True)
         self.liste.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
         self.liste.currentItemChanged.connect(self.zeigen)
         self.liste.itemDoubleClicked.connect(lambda *a: self.uebernehmen())
         split.addWidget(self.liste)
         self.info = QtWidgets.QTextBrowser(); self.info.setOpenExternalLinks(True)
         split.addWidget(self.info)
         split.setSizes([620, 480])
         lay.addWidget(split, 1)
         self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color:gray"); self.status.setWordWrap(True)
         lay.addWidget(self.status)
         kn = QtWidgets.QHBoxLayout()
         def knopf(text, fn, tip=""):
            b = QtWidgets.QPushButton(text); b.clicked.connect(fn); b.setToolTip(tip); kn.addWidget(b); return b
         knopf("Als Akkutyp übernehmen", self.uebernehmen, "Legt einen Akkutyp (Vorlage der Akku-Datenbank) mit diesen Werten an")
         imp = knopf("Importieren …", lambda: None)
         m = QtWidgets.QMenu(imp)
         m.addAction("Akkuvorlagen (.akkuvorlage) …", lambda: self._import("toml"))
         m.addAction("Tabelle (CSV) …", lambda: self._import("csv"))
         m.addAction("ChargeProfessional-Datenbank (accu.alc) …", lambda: self._import("alc"))
         m.addAction("ISI/TUM-Zelldatenbank (XLSX, CC BY 4.0) …", lambda: self._import("isi"))
         imp.setMenu(m)
         exp = knopf("Exportieren …", lambda: None)
         m2 = QtWidgets.QMenu(exp)
         m2.addAction("Auswahl als Akkuvorlage (.akkuvorlage) …", lambda: self._export("toml"))
         m2.addAction("Auswahl als Tabelle (CSV) …", lambda: self._export("csv"))
         m2.addSeparator()
         m2.addAction("Auswahl teilen (AirDrop, Mail …) …", lambda: self._tauschen("teilen"))
         m2.addAction("Auswahl per Mail senden …", lambda: self._tauschen("mail"))
         m2.addAction("Auswahl zur Prüfung einreichen …", self._einreichen)
         exp.setMenu(m2)
         self._exportknopf = exp
         knopf("Ordner öffnen", self._ordner, "Eigene Sammlungen: " + eigener_ordner())
         knopf("Neu laden", lambda: (alle(neu_laden=True), self.fuellen()))
         self.fehlerknopf = knopf("Fehler …", self._fehler)
         knopf("Aktualisierungen prüfen …", lambda: aenderungen_zeigen(self, immer=True))
         kn.addStretch(1)
         zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.accept); kn.addWidget(zu)
         lay.addLayout(kn)
         self.geraete = _geraete_beschreibungen()
         self.fuellen()

      def fuellen(self, *a):
         """Füllt die Liste nach Suchtext und Filtern neu. / Refills the list according to search text and filters."""
         kat = alle()
         self.liste.setSortingEnabled(False)
         self.liste.clear()
         treffer = suchen(self.suche.text(), self.typ.currentData())
         for v in treffer:
            c = kapazitaet_mah(v)
            it = QtWidgets.QTreeWidgetItem([v.get("bezeichnung", v["id"]), v.get("hersteller", ""),
                                            TYP_LANG[v["akkutyp"]].split(" (")[0], v.get("bauform", ""),
                                            ("%d mAh" % round(c)) if c else "", v.get("sicherheit", ""),
                                            v.get("_sammlung", "") + (" *" if v.get("_eigen") else "")])
            it.setData(0, QtCore.Qt.UserRole, v["id"])
            ok, hinw = geraete_status(v, self.geraete)
            if not ok:
               # Mac-App 3.4: kein eingerichtetes Gerät kann diese Vorlage (z. B. Zellenzahl) – ausgrauen
               # no configured device can handle this template – grey out, do not reject
               for i in range(7):
                  it.setForeground(i, QtGui.QBrush(QtGui.QColor("#999")))
               it.setToolTip(0, "Mit den eingerichteten Geräten nicht ladbar:\n" + "\n".join(hinw))
            if v.get("_mitgeliefert_neuer"):
               it.setForeground(0, QtGui.QBrush(QtGui.QColor("#b60")))
            self.liste.addTopLevelItem(it)
         self.liste.setSortingEnabled(True)
         for i in range(7):
            self.liste.resizeColumnToContents(i)
         self.status.setText("%d von %d Vorlagen · eigene Sammlungen in %s%s" % (
            len(treffer), len(kat["reihe"]), eigener_ordner(),
            (" · %d Fehler beim Einlesen" % len(kat["fehler"])) if kat["fehler"] else ""))
         self.fehlerknopf.setText("Fehler (%d) …" % len(kat["fehler"]) if kat["fehler"] else "Prüfbericht …")
         if self.liste.topLevelItemCount():
            self.liste.setCurrentItem(self.liste.topLevelItem(0))
         else:
            self.info.setHtml("<p style='color:gray'>Keine passende Vorlage.</p>")

      def _gewaehlt(self):
         its = self.liste.selectedItems() or ([self.liste.currentItem()] if self.liste.currentItem() else [])
         return [vorlage(it.data(0, QtCore.Qt.UserRole)) for it in its if it is not None]

      def zeigen(self, it, *_):
         """Zeigt das Datenblatt der gewählten Vorlage. / Shows the data sheet of the selected template."""
         if it is None:
            return
         v = vorlage(it.data(0, QtCore.Qt.UserRole))
         if v:
            self.info.setHtml(html(v, self.geraete))

      def uebernehmen(self):
         """Übernimmt die gewählten Vorlagen als eigene Akkutypen. / Adopts the selected templates as own battery types."""
         vs = [v for v in self._gewaehlt() if v]
         if not vs:
            return
         neu, da = [], []
         for v in vs:
            vid, angelegt = uebernehmen(v)
            (neu if angelegt else da).append(v.get("bezeichnung", v["id"]))
         t = []
         if neu:
            t.append("Als Akkutyp angelegt: " + ", ".join(neu))
         if da:
            t.append("Schon vorhanden (verknüpft): " + ", ".join(da))
         QtWidgets.QMessageBox.information(self, "Akkuvorlagen-Katalog",
                                           "\n".join(t) + "\n\nZu finden unter Akkus → Akkutypen (Vorlagen).")

      def _import(self, art):
         """Importiert eine Datei der gewählten Art (TOML, CSV, accu.alc, Excel) als eigene Sammlung.
         Imports a file of the chosen kind (TOML, CSV, accu.alc, Excel) as an own collection."""
         filt = {"toml": "Akkuvorlagen (*.akkuvorlage *.toml)", "csv": "CSV (*.csv *.txt)",
                 "alc": "ChargeProfessional (*.alc)", "isi": "Excel (*.xlsx)"}[art]
         pfad, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Akkuvorlagen importieren", os.path.expanduser("~"), filt)
         if not pfad:
            return
         fn = {"toml": import_toml, "csv": import_csv, "alc": import_accu_alc, "isi": import_isi_xlsx}[art]
         try:
            e = fn(pfad)
         except Exception as ex:
            QtWidgets.QMessageBox.warning(self, "Import", "Import fehlgeschlagen: %s" % ex); return
         t = "%d Vorlagen übernommen%s." % (len(e["vorlagen"]), (" nach\n" + e["pfad"]) if e["pfad"] else "")
         if art == "isi" and e["vorlagen"]:
            t += "\n\nLizenz: " + ISI_LIZENZ
         if e["fehler"]:
            t += "\n\n%d Fehler (nicht übernommen):\n" % len(e["fehler"]) + "\n".join(e["fehler"][:15])
         if e["hinweise"]:
            t += "\n\nHinweise:\n" + "\n".join(e["hinweise"][:10])
         QtWidgets.QMessageBox.information(self, "Import", t)
         self.fuellen()

      def _export(self, art):
         """Exportiert die gewählten Vorlagen als TOML oder CSV. / Exports the selected templates as TOML or CSV."""
         vs = [v for v in self._gewaehlt() if v]
         if not vs:
            QtWidgets.QMessageBox.information(self, "Export", "Bitte zuerst Vorlagen wählen (mehrere mit ⌘/Umschalt)."); return
         if art == "toml":
            # Mac-App 0.9.3: Sammelname in der Programmsprache / collective name in the program language
            from . import texte as _TXT
            vorschlag = _slug(vs[0].get("bezeichnung") or vs[0]["id"]) if len(vs) == 1 else _TXT.t("dateiname.akkuvorlagen")
            vorschlag += ENDUNG
         else:
            from . import texte as _TXT
            vorschlag = _TXT.t("dateiname.akkuvorlagen") + ".csv"
         oeffnen = False
         if art == "toml":
            pfad, _ = QtWidgets.QFileDialog.getSaveFileName(
               self, "Akkuvorlagen exportieren", os.path.join(os.path.expanduser("~"), vorschlag),
               "Akkuvorlagen (*.akkuvorlage)")
         else:
            # Mac-App 0.8.8: CSV mit „Speichern“ / „Speichern und öffnen“ (Vorlagendateien würden beim Öffnen
            # wieder eingelesen – dort nur „Speichern“) / CSV with two buttons (template files would re-import)
            from .speichern import speichern_unter
            pfad, oeffnen = speichern_unter(self, "Akkuvorlagen exportieren", os.path.join(
               os.path.expanduser("~"), vorschlag), "CSV (*.csv)", "csv")
         if not pfad:
            return
         if art == "toml":
            nennung = self._nennung(vs)
            if nennung is None:
               return
            pfad = export_toml(vs, pfad, self._sammlungsname(vs), nennung)
         else:
            export_csv(vs, pfad)
         from .speichern import oeffnen_falls
         if not oeffnen_falls(pfad, oeffnen):
            QtWidgets.QMessageBox.information(self, "Export", "%d Vorlagen gespeichert:\n%s" % (len(vs), pfad))

      # Mac-App 3.4: Namensnennung, Teilen, Mail, Einreichen / attribution, share, mail, submit
      def _nennung(self, vs):
         """Namensnennung für eigene Angaben erfragen (None = abgebrochen).
         Asks for the attribution of own entries (None = cancelled)."""
         if not any(v.get("_eigen", True) for v in vs):
            return ""
         from .alcconfig import ALCCONFIG
         try:
            alt = ALCCONFIG.get("pyalc7t", "akkuvorlage_nennung", "")
         except Exception:
            alt = ""
         nennung, ok = QtWidgets.QInputDialog.getText(
            self, "Namensnennung (CC BY 4.0)",
            "Exportierte Akkuvorlagen stehen unter CC BY 4.0.\nWie sollen eigene Angaben genannt werden\n"
            "(Name, Kürzel oder Projekt – keine Mailadresse; leer = „Ersteller dieser Datei“)?", text=alt)
         if not ok:
            return None
         try:
            ALCCONFIG.put("pyalc7t", "akkuvorlage_nennung", nennung.strip()); ALCCONFIG.save()
         except Exception:
            pass
         return nennung

      @staticmethod
      def _sammlungsname(vs):
         return "Akkuvorlagen" if len(vs) > 1 else (vs[0].get("bezeichnung") or vs[0]["id"])

      def _auswahl(self):
         """Gewählte Vorlagen; ohne Auswahl ein Hinweis. / Selected templates; shows a hint if there is no selection."""
         vs = [v for v in self._gewaehlt() if v]
         if not vs:
            QtWidgets.QMessageBox.information(self, "Akkuvorlagen", "Bitte zuerst Vorlagen wählen (mehrere mit ⌘/Umschalt).")
         return vs

      def _tauschen(self, wie):
         """Gewählte Vorlagen als Datei teilen oder per Mail senden. / Shares the selected templates or sends them by mail."""
         vs = self._auswahl()
         if not vs:
            return
         nennung = self._nennung(vs)
         if nennung is None:
            return
         from . import einreichen
         name = (_slug(vs[0].get("bezeichnung") or vs[0]["id"]) if len(vs) == 1 else "Akkuvorlagen") + ENDUNG
         pfad = export_toml(vs, os.path.join(einreichen.tauschordner(), name), self._sammlungsname(vs), nennung)
         einreichen.teilen_oder_mailen(self, self._exportknopf, "akkuvorlage", [pfad], wie)

      def _einreichen(self):
         """Gewählte Vorlagen zur Aufnahme in die Sammlung einreichen. / Submits the selected templates for the collection."""
         vs = self._auswahl()
         if not vs:
            return
         nennung = self._nennung(vs)
         if nennung is None:
            return
         from . import einreichen
         text = toml_text([_sauber(v) for v in vs], self._sammlungsname(vs), namensnennung(vs, nennung))
         einreichen.einreichen_dialog(self, "akkuvorlage", text, self._sammlungsname(vs))

      def _ordner(self):
         """Öffnet den eigenen Vorlagen-Ordner (wird bei Bedarf angelegt). / Opens the own template folder (created if needed)."""
         os.makedirs(eigener_ordner(), exist_ok=True)
         from . import plattform
         plattform.oeffnen(eigener_ordner())

      def _fehler(self):
         """Zeigt Ladefehler und Hinweise des Katalogs. / Shows load errors and hints of the catalogue."""
         kat = alle()
         t = "\n".join(["Fehler (Vorlage nicht geladen):"] + (kat["fehler"] or ["keine"]) +
                       ["", "Hinweise:"] + (kat["hinweise"] or ["keine"]))
         d = QtWidgets.QDialog(self); d.setWindowTitle("Prüfbericht Akkuvorlagen"); d.resize(800, 500)
         l = QtWidgets.QVBoxLayout(d); tb = QtWidgets.QPlainTextEdit(t); tb.setReadOnly(True); l.addWidget(tb)
         b = QtWidgets.QPushButton("Schließen"); b.clicked.connect(d.accept); l.addWidget(b)
         d.exec()

   return _Dlg()


def aenderungen_zeigen(parent=None, immer=False):
   """Feldvergleich für Akkutypen mit neuerer Katalogfassung; Übernahme nur auf Ja (je Akkutyp).
   Field comparison for types with a newer catalogue version; adopted only on Yes (per type)."""
   QtCore, QtWidgets, QtGui = _qt()
   try:
      liste = aenderungen()
   except Exception as e:
      if immer:
         QtWidgets.QMessageBox.warning(parent, "Akkuvorlagen", "Vergleich nicht möglich: %s" % e)
      return 0
   if not liste:
      if immer:
         QtWidgets.QMessageBox.information(parent, "Akkuvorlagen", "Alle aus dem Katalog übernommenen Akkutypen sind aktuell.")
      return 0
   n = 0
   for e in liste:
      r, v = e["zeile"], e["vorlage"]
      if not e["felder"]:
         aenderung_ablehnen(r["id"], v); continue
      zeilen = "".join("<tr><td>%s</td><td>%s</td><td>→</td><td><b>%s</b></td></tr>" % (
         _esc(t), _esc(_anz(s, a)), _esc(_anz(s, b))) for s, t, a, b in e["felder"])
      box = QtWidgets.QMessageBox(parent)
      box.setWindowTitle("Herstellerdaten geändert")
      box.setTextFormat(QtCore.Qt.RichText)
      box.setText("<p>Für den Akkutyp <b>%s</b> gibt es neuere Katalogwerte (Fassung %s → %d):</p>"
                  "<table cellspacing=4>%s</table><p>Übernehmen?</p>" % (
                     _esc(r["name"]), r["katalog_version"] or 0, v["version"], zeilen))
      box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel)
      box.button(QtWidgets.QMessageBox.Yes).setText("Ja, übernehmen")
      box.button(QtWidgets.QMessageBox.No).setText("Nein, behalten")
      box.button(QtWidgets.QMessageBox.Cancel).setText("Später fragen")
      a = box.exec()
      if a == QtWidgets.QMessageBox.Yes:
         aenderung_uebernehmen(r["id"], v); n += 1
      elif a == QtWidgets.QMessageBox.No:
         aenderung_ablehnen(r["id"], v)
      else:
         break
   return n


def _anz(spalte, w):
   """Zellwert einer Spalte als Anzeigetext. / Returns the display text for a cell value of a column."""
   if spalte == "akkutyp":
      return dict_akku_typ.get(w, str(w))
   if spalte == "lsd":
      return "ja" if w else "nein"
   if isinstance(w, float):
      return _fz(w)
   return "" if w is None else str(w)


def einrichten(alc, menu):
   """Menüpunkt und (verzögert) Prüfung auf neuere Katalogfassungen. / menu item and delayed update check."""
   QtCore, QtWidgets, QtGui = _qt()
   a = menu.addAction("Akkuvorlagen-Katalog …")
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("katalog", lambda: KatalogDialog(alc.ui), lambda: alc.schnellstart.info() if hasattr(alc, "schnellstart") else None))
   QtCore.QTimer.singleShot(4000, lambda: aenderungen_zeigen(alc.ui))
