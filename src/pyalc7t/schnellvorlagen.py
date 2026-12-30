# -*- coding: utf-8 -*-
"""
schnellvorlagen.py – Mac-App 0.9.2: Akkuvorlagen „schnell anlegen“ (9-V-Block, Rundzellen, Packs, Knopfzellen, Blei …).
schnellvorlagen.py – Mac app 0.9.2: quick battery templates (9 V block, round cells, packs, button cells, lead …).

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Die Daten stehen in EINER Datei akkuvorlagen/schnellvorlagen.toml (Programm, Webseite und App), die Texte im
    Katalog ([schnellvorlage], DE/EN). Eine Vorlage füllt nur das Formular „Akkutyp anlegen“ vor (Chemie, Zellen,
    Nennspannung, Kapazität, vorsichtige Ströme); alles bleibt änderbar, gespeichert wird erst beim Anlegen.
    Gesperrt ist eine Vorlage, wenn kein bekanntes Ladegerät ihre Familie kann (Lithium, Blei, RAM) oder sie nur ein
    Hinweis ist (Einwegbatterien, ML/VL-Knopfzellen).
EN: The data is in ONE file akkuvorlagen/schnellvorlagen.toml (program, web page and app), the texts in the
    catalogue. A template only prefills the "create battery type" form; everything stays editable. A template is
    locked when no known charger supports its family (lithium, lead, RAM) or when it is only a hint.
"""
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import tomllib

from .alccore import (AKKU_TYP_NIMH, AKKU_TYP_NICD, AKKU_TYP_BLEI, AKKU_TYP_LIPO, AKKU_TYP_RAM, AKKU_TYP_AGM,
                      AKKU_TYP_NICD_NIMH, AKKU_TYP_ENELOOP, AKKU_TYPEN_LI, dict_akku_typ)

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "akkuvorlagen", "schnellvorlagen.toml")
FORMAT = "akku-werkzeug-schnellvorlagen"
GRUPPEN = ("9v", "rund", "klein", "dect", "modell", "werkzeug", "notlicht", "flach", "knopf", "blei", "hinweis")
FAMILIEN = ("ni", "blei", "li", "ram", "einweg")

# Akkutyp-Schlüssel der Datei → Gerätecode der App (liml/einweg: nicht ladbar)
# battery type key of the file → app code (liml/einweg: not chargeable)
AKKUTYP_CODE = {"nimh": AKKU_TYP_NIMH, "nicd": AKKU_TYP_NICD, "blei": AKKU_TYP_BLEI, "lipo": AKKU_TYP_LIPO,
                "ram": AKKU_TYP_RAM}
# Wert für das Datenbankfeld „Bauform“ (wie die Auswahllisten in akku_anlegen.BAUFORMEN) / database "shape" value
BAUFORM_DB = {"9v": "9V-Block", "aa": T.kennung("AA (Mignon)"), "aaa": T.kennung("AAA (Micro)"), "c": T.kennung("C (Baby)"), "d": "D (Mono)",
              "n": T.kennung("Lady (N)"), "aaaa": "AAAA", "23aa": "2/3-AA", "subc": "Sub-C", "pack_aaa": T.kennung("Akkupack"),
              "pack_aa": T.kennung("Akkupack"), "pack_23aa": T.kennung("Akkupack"), "pack_subc": T.kennung("Akkupack"), "werkzeug": T.kennung("Akkupack"),
              "flach": T.kennung("Akkupack"), "knopf": T.kennung("Knopfzelle"), "knopf_pack": T.kennung("Akkupack"), "lir2032": "LIR2032",
              "ml": T.kennung("Knopfzelle"), "blei": "Pb-Block", "einweg": "", "flach_3lr12": ""}
# Wert für das Datenbankfeld „Zellchemie“ (wie die Auswahlliste im Akkutyp-Fenster) / database "chemistry" value
CHEMIE_DB = {"nimh": "NiMH", "nicd": "NiCd", "blei": "Blei-Gel/AGM", "lipo": "Li-Ion", "ram": "RAM"}
# Familien, die ein Gerätecode abdeckt / families covered by a device code
_FAMILIE_CODES = {"ni": (AKKU_TYP_NICD_NIMH, AKKU_TYP_NICD, AKKU_TYP_NIMH, AKKU_TYP_ENELOOP),
                  "blei": (AKKU_TYP_BLEI, AKKU_TYP_AGM), "li": tuple(AKKU_TYPEN_LI), "ram": (AKKU_TYP_RAM,)}
_CACHE = {}


def laden(pfad=None, neu=False):
   """Alle Vorlagen der Datei als Liste von dicts (fehlt die Datei oder ist sie kaputt: leer).
   all templates of the file as a list of dicts (missing or broken file: empty)."""
   pfad = pfad or DATEI
   if pfad in _CACHE and not neu:
      return _CACHE[pfad]
   try:
      with open(pfad, "rb") as fh:
         roh = tomllib.load(fh)
      liste = [dict(v) for v in roh.get("vorlage", []) if isinstance(v, dict) and v.get("id")] \
         if roh.get("format") == FORMAT else []
   except (OSError, ValueError):
      liste = []
   liste = mit_flachkopf(liste)
   _CACHE[pfad] = liste
   return liste


# Mac-App 0.9.3: Flachkopf-Varianten (ohne Pluspol-Nippel) nur für die gängigen Zellen – je eine AA- und AAA-NiMH-
# Rundzelle (die verbreiteten LSD-Größen 2000 bzw. 750 mAh) und, falls die Datei eine hat, eine Li-Ion-18650-Zelle;
# dieselben Werte, nur das Merkmal ist gesetzt. Andere Zellen markiert man am Akkutyp selbst. Die Datei bleibt
# unverändert (keine doppelte Pflege). (Vorher vierzehn Varianten – zu unübersichtlich.)
# 0.9.3: flat-top variants (no positive nub) only for the common cells – one AA and one AAA NiMH round cell (the
# widespread LSD sizes 2000 and 750 mAh) and, if the file has one, one Li-ion 18650 cell; same values, only the
# attribute is set. Other cells are marked on the battery type itself. The file stays unchanged. (Previously
# fourteen variants – too cluttered.)
FLACHKOPF_FORMEN = ("aa", "aaa", "18650")
FLACHKOPF_VORLAGEN = ("rund-aa-nimh-1z-2000", "rund-aaa-nimh-1z-750")


def _flachkopf_grund(liste):
   """ids der Vorlagen, die eine Flachkopf-Variante bekommen: die festen AA/AAA-NiMH-Vorlagen und die erste
   ladbare Li-Ion-18650-Einzelzelle (falls vorhanden).
   ids of the templates that get a flat-top variant: the fixed AA/AAA NiMH ones and the first chargeable Li-ion
   18650 single cell (if any)."""
   ids = {v["id"] for v in liste if v.get("id") in FLACHKOPF_VORLAGEN}
   li = next((v for v in liste if v.get("gruppe") == "rund" and v.get("form") == "18650"
              and v.get("akkutyp") == "lipo" and int(v.get("zellen", 1)) == 1 and v.get("laden", True)), None)
   if li is not None:
      ids.add(li["id"])
   return ids


def mit_flachkopf(liste):
   """Liste um die Flachkopf-Varianten ergänzen (direkt hinter der jeweiligen Vorlage; id + „-flachkopf“).
   add the flat-top variants to the list (right after each template; id + "-flachkopf")."""
   grund = _flachkopf_grund(liste)
   erg = []
   for v in liste:
      erg.append(v)
      if v.get("id") in grund and not v.get("flachkopf"):
         erg.append(dict(v, id=v["id"] + "-flachkopf", flachkopf=True))
   return erg


def vorlage(vid):
   """Eine Vorlage nach id oder None. / one template by id or None."""
   return next((v for v in laden() if v["id"] == vid), None)


def pruefen(liste=None):
   """Fehlerliste der Datei (für Tests und den Bau): Zellzahl/Spannung, Ströme vorsichtig, Schlüssel bekannt.
   error list of the file (tests and build): cells/voltage consistent, cautious currents, known keys."""
   zell_u = {"nimh": 1.2, "nicd": 1.2, "blei": 2.0, "lipo": 3.7, "ram": 1.5, "einweg": 1.5, "liml": 3.0}
   f = []
   for v in (liste if liste is not None else laden()):
      i = v.get("id", "?")
      if v.get("gruppe") not in GRUPPEN:
         f.append(T.KText("c_schnellvorlagen.gruppe_unbekannt") % i)
      if v.get("familie") not in FAMILIEN:
         f.append(T.KText("c_schnellvorlagen.familie_unbekannt") % i)
      if v.get("form") not in BAUFORM_DB:
         f.append(T.KText("c_schnellvorlagen.form_unbekannt") % i)
      if abs(zell_u.get(v.get("akkutyp"), 0) * int(v.get("zellen", 0)) - float(v.get("u_nenn_v", -1))) > 0.01:
         f.append(T.KText("c_schnellvorlagen.u_nenn_passt_nicht") % i)
      if v.get("laden", True):
         c = float(v.get("kap_mah", 0)) / 1000.0
         if v.get("akkutyp") not in AKKUTYP_CODE or c <= 0:
            f.append(T.KText("c_schnellvorlagen.ladbar_braucht") % i)
         elif not 0 < float(v["ilad_a"]) <= 0.5 * c + 1e-9:
            f.append(T.KText("c_schnellvorlagen.ladestrom_hoch") % i)
         elif not 0 < float(v["ientl_a"]) <= 0.5 * c + 1e-9:
            f.append(T.KText("c_schnellvorlagen.entladestrom_hoch") % i)
         if v.get("familie") == "blei" and float(v["ilad_a"]) > 0.25 * c + 1e-9:
            f.append(T.KText("c_schnellvorlagen.blei_hoch") % i)
         if v.get("gruppe") == "knopf" and float(v["ilad_a"]) > 0.1 * c + 1e-9:
            f.append(T.KText("c_schnellvorlagen.knopf_hoch") % i)
      elif v.get("familie") != "einweg":
         f.append(T.KText("c_schnellvorlagen.nicht_ladbar_einweg") % i)
   return f


def _zahl(x, sprache_, stellen=None):
   """Zahl ohne überflüssige Nullen mit dem Dezimalzeichen der Sprache. / number with the language's decimal sign."""
   from . import texte
   s = ("%.*f" % (stellen, x)) if stellen is not None else ("%.3f" % x).rstrip("0").rstrip(".")
   return s.replace(".", texte._sprachwert(sprache_, "dezimal", "."))


def kapazitaet_text(mah, sprache_=None):
   """„2500 mAh“ bzw. ab 10 Ah „12 Ah“. / "2500 mAh" or from 10 Ah "12 Ah"."""
   if mah >= 10000:
      return "%s Ah" % _zahl(mah / 1000.0, sprache_)
   return "%d mAh" % mah


def _name_grund(v, sprache_=None):
   """Anzeigename aus den Katalogtexten, z. B. „9-V-Block NiMH 8,4 V (7 Zellen) 200 mAh“.
   display name from the catalogue texts, e.g. "9 V block NiMH 8.4 V (7 cells) 200 mAh"."""
   from . import texte as T
   form = T.t("schnellvorlage.bf_" + v["form"], sprache_)
   chemie = T.t("schnellvorlage.c_" + v["akkutyp"], sprache_)
   if v.get("zusatz"):
      chemie += " " + T.t("schnellvorlage.z_" + v["zusatz"], sprache_)
   if v.get("lsd"):
      chemie += " " + T.t("schnellvorlage.lsd", sprache_)
   if not v.get("kap_mah"):
      return T.t("schnellvorlage.name_ohne_kap", sprache_, form=form, chemie=chemie)
   kap = kapazitaet_text(int(v["kap_mah"]), sprache_)
   if int(v.get("zellen", 1)) == 1:
      return T.t("schnellvorlage.name_einzel", sprache_, form=form, chemie=chemie, kapazitaet=kap)
   return T.t("schnellvorlage.name_mehr", sprache_, form=form, chemie=chemie, zellen=int(v["zellen"]),
              spannung=_zahl(float(v["u_nenn_v"]), sprache_), kapazitaet=kap)


def name(v, sprache_=None):
   """Anzeigename; Mac-App 0.9.3: bei Flachkopf-Varianten mit „… Flachkopf“ am Ende.
   display name; 0.9.3: flat-top variants end with "… flat top"."""
   n = _name_grund(v, sprache_)
   if v.get("flachkopf"):
      from . import flachkopf as FK
      n = FK.name_schnellvorlage(n, sprache_)
   return n


def familien_der_treiber(treiber):
   """Familien (ni, blei, li, ram), die mindestens einer der genannten Treiber laden kann.
   families (ni, lead, li, RAM) that at least one of the given drivers can charge."""
   from . import treiber as TR
   codes = set()
   for k in treiber or ():
      try:
         codes.update(TR.modell(k).akkutypen or ())
      except Exception:
         _plog.debug("familien_der_treiber: Treiber je Familie ausgelassen", exc_info=True)
         continue
   return {f for f, cs in _FAMILIE_CODES.items() if codes.intersection(cs)}


def mindeststrom(treiber):
   """[(Gerätename, kleinster einstellbarer Strom in A)] der genannten Treiber (laut Treiberdatei).
   [(device name, smallest settable current in A)] of the given drivers (from the driver file)."""
   from . import treiber as TR
   erg = []
   for k in treiber or ():
      try:
         b = TR.modell(k)
         sm = (b.beschreibung.daten.get("kanaele", {}) or {}).get("strom_min") if b.beschreibung else None
         if sm:
            erg.append((b.name, float(min(sm))))
      except Exception:
         _plog.debug("mindeststrom: Treiber ausgelassen (Mindeststrom)", exc_info=True)
         continue
   return erg


def sperrgrund(v, familien, sprache_=None):
   """Leer = anwendbar; sonst der Grund (Einweg/ML-VL immer, Lithium/Blei/RAM ohne passendes Gerät).
   empty = usable; otherwise the reason (one-way/ML-VL always, lithium/lead/RAM without a suitable device)."""
   from . import texte as T
   if not v.get("laden", True) or v.get("familie") == "einweg":
      return T.t("schnellvorlage.sperre_einweg", sprache_)
   f = v.get("familie")
   if f in ("li", "blei", "ram") and f not in (familien or set()):
      return T.t("schnellvorlage.sperre_" + f, sprache_)
   return ""


def strom_warnungen(v, treiber, sprache_=None):
   """Hinweis „Gerät lädt zu stark“, wenn der kleinste Strom eines Geräts über dem Vorschlag liegt (Knopfzellen …).
   note "device charges too hard" when a device's smallest current is above the suggestion (button cells …)."""
   from . import texte as T
   if not v.get("laden", True):
      return []
   return [T.t("schnellvorlage.strom_zu_klein", sprache_, geraet=n, min=_zahl(m, sprache_),
               vorschlag=_zahl(float(v["ilad_a"]), sprache_))
           for n, m in mindeststrom(treiber) if m > float(v["ilad_a"]) + 1e-9]


def gruppen(sprache_=None):
   """[(Schlüssel, Text)] der Gruppen in fester Reihenfolge. / [(key, text)] of the groups in fixed order."""
   from . import texte as T
   return [(g, T.t("schnellvorlage.g_" + g, sprache_)) for g in GRUPPEN]


def eintrag(v, sprache_=None, treiber=None, familien=None):
   """Eine Vorlage für Oberflächen und API: Name, Gruppe, Werte für das Formular, Hinweise, Sperre, Suchtext.
   one template for interfaces and API: name, group, form values, notes, lock, search text."""
   from . import texte as T
   fam = familien if familien is not None else familien_der_treiber(treiber)
   code = AKKUTYP_CODE.get(v.get("akkutyp"))
   chemie = CHEMIE_DB.get(v.get("akkutyp"), "")
   if v.get("lsd") and chemie == "NiMH":
      chemie = T.kennung("NiMH (LSD, geringe Selbstentladung)")
   hinweise = [T.t("schnellvorlage.h_" + h, sprache_) for h in v.get("hinweise") or []]
   hinweise += strom_warnungen(v, treiber, sprache_)
   sg = sperrgrund(v, fam, sprache_)
   n = name(v, sprache_)
   g = T.t("schnellvorlage.g_" + v["gruppe"], sprache_)
   return dict(id=v["id"], gruppe=v["gruppe"], gruppe_text=g, familie=v["familie"], name=n,
               # Mac-App 0.9.3.1 (zweiter Windows-Test): Anzeigename des Akkutyps in der Sprache („Blei“ → „Lead-acid“);
               # der Code in „akkutyp“ bleibt der gespeicherte Wert.
               # 0.9.3.1 (second Windows test): display name of the battery type in the language; the code stays.
               akkutyp=code, akkutyp_name=T.uebersetzen(dict_akku_typ.get(code, ""), sprache_) if code is not None else "",
               chemie_text=T.t("schnellvorlage.c_" + v["akkutyp"], sprache_),
               zellen=int(v.get("zellen", 1)), u_nenn_v=float(v.get("u_nenn_v", 0)),
               cnenn=round(float(v.get("kap_mah", 0)) / 1000.0, 4), ilad=float(v.get("ilad_a", 0)),
               ientl=float(v.get("ientl_a", 0)), bauform=BAUFORM_DB.get(v["form"], ""), chemie=chemie,
               lsd=bool(v.get("lsd")), hinweise=hinweise, gesperrt=bool(sg), sperrgrund=sg,
               # Mac-App 0.9.3: Merkmal Flachkopf (wird beim Anlegen des Akkutyps übernommen) / flat-top attribute
               flachkopf=bool(v.get("flachkopf")),
               suchtext=" ".join([n, g, v["akkutyp"], "%g V" % float(v.get("u_nenn_v", 0))]
                                 + (["ft flachkopf flat top"] if v.get("flachkopf") else [])).lower())


def liste(sprache_=None, treiber=None):
   """Alle Vorlagen als Einträge (siehe eintrag), Gruppen in fester Reihenfolge.
   all templates as entries (see eintrag), groups in fixed order."""
   fam = familien_der_treiber(treiber)
   reihe = {g: i for i, g in enumerate(GRUPPEN)}
   vs = sorted(laden(), key=lambda v: reihe.get(v.get("gruppe"), 99))
   return [eintrag(v, sprache_, treiber, fam) for v in vs]


def filtern(eintraege, text="", gruppe="", familie=""):
   """Einträge nach Suchtext (alle Wörter), Gruppe und Familie filtern. / filter by search words, group and family."""
   woerter = [w for w in str(text or "").lower().replace(",", ".").split() if w]
   erg = []
   for e in eintraege:
      if gruppe and e["gruppe"] != gruppe:
         continue
      if familie and e["familie"] != familie:
         continue
      s = e["suchtext"].replace(",", ".")
      if all(w in s for w in woerter):
         erg.append(e)
   return erg


def formular(e, sprache_=None):
   """Werte für akku_anlegen.typ_anlegen (name, akkutyp, zellen, cnenn, ilad, ientl, bauform, chemie, lsd, notiz,
   profil = "fest", damit die vorsichtigen Ströme gelten).
   values for akku_anlegen.typ_anlegen; 0.9.3 also flachkopf. A locked template raises ValueError."""
   if e.get("gesperrt"):
      raise ValueError(e.get("sperrgrund") or "gesperrt")
   from . import texte as T
   notiz = T.t("schnellvorlage.notiz", sprache_) + (" " + " ".join(e["hinweise"]) if e.get("hinweise") else "")
   return dict(name=e["name"][:80], akkutyp=e["akkutyp"], zellen=e["zellen"], cnenn=e["cnenn"], ilad=e["ilad"],
               ientl=e["ientl"], bauform=e["bauform"], chemie=e["chemie"], lsd=e["lsd"], notiz=notiz[:400], profil="fest",
               flachkopf=bool(e.get("flachkopf")))


def bekannte_treiber(bild_geraete=None, alc=None):
   """Treiberschlüssel der verbundenen Geräte (Zustandsbild bzw. Hauptfenster) und der gemerkten Geräte.
   driver keys of the connected devices (state picture or main window) and of the remembered devices."""
   t = set()
   for g in bild_geraete or ():
      if isinstance(g, dict) and g.get("treiber"):
         t.add(str(g["treiber"]))
   for g in list(getattr(alc, "geraete", None) or []):
      k = getattr(g, "modell", None)
      if isinstance(k, str) and k:
         t.add(str(k))
   try:
      from . import geraetemerker as GM
      for g in GM.liste():
         if g.get("modell"):
            t.add(str(g["modell"]))
   except Exception:
      _plog.debug("bekannte_treiber: gemerkte Geräte", exc_info=True)
   return sorted(t)


def json_fuer_app():
   """Rohdaten für android/assets/texte.json (die App baut Namen und Hinweise aus dem Katalog).
   raw data for the app (the app builds names and notes from the catalogue)."""
   return dict(format=FORMAT, gruppen=list(GRUPPEN), vorlagen=laden(), bauform_db=BAUFORM_DB, chemie_db=CHEMIE_DB,
               akkutyp_code={k: int(v) for k, v in AKKUTYP_CODE.items()})
