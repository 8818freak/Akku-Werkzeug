# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): Akkutyp nach Eigenschaften suchen, mit Rangfolge. Durchsucht die eigenen Akkutypen
# (Datenbank) und den Akkuvorlagen-Katalog. Je Merkmal eine gewichtete Punktzahl 0…1 (Zahlen nach Abweichung in %),
# Trefferquote = gewichteter Mittelwert in %, exakte Treffer (100 %) zuerst, dann absteigend nach Nähe.
# Im Mac-Dienst gerechnet (GET /api/v1/akkutypen/suche), gleich für Desktop, Webseite und App. Ohne Qt.
# Mac app 0.8.10 (0.9 part 2): find battery types by properties, ranked. Searches own battery types (database) and
# the template catalogue. Weighted score 0…1 per property (numbers by deviation in %), match = weighted mean in %,
# exact matches (100 %) first, then descending by closeness. Computed in the Mac service. No Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import re

from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

# Merkmal → (Gewicht, Toleranz in % für 0 Punkte bei Zahlen) / property → (weight, tolerance in % for zero points)
GEWICHTE = {"chemie": (3.0, None), "spannung": (2.0, 25.0), "zellen": (2.0, 100.0), "kapazitaet": (2.0, 50.0),
            "bauform": (3.0, None), "laenge": (1.0, 20.0), "durchmesser": (1.0, 20.0), "gewicht": (1.0, 30.0),
            "stecker": (1.0, None), "hersteller": (1.5, None), "freitext": (1.0, None)}
MERKMALE = tuple(GEWICHTE)
# Mac-App 0.9.3.1: (deutsch, englisch) aus dem Katalog / (German, English) from the catalogue
NAMEN = {m: T.beide("c_typsuche." + m) for m in MERKMALE}

# Chemie-Schlüssel und Familien / chemistry keys and families
_CHEMIE_ALIAS = {"nimh": "nimh", "ni-mh": "nimh", "nicd": "nicd", "ni-cd": "nicd", "nicd/nimh": "nicd_nimh",
                 "nicd_nimh": "nicd_nimh", "eneloop": "eneloop", "lsd-nimh": "nimh", "li-ion": "liion",
                 "liion": "liion", "li ion": "liion", "lithium-ion": "liion", "lipo": "lipo", "li-po": "lipo",
                 "lifepo4": "lifepo4", "lfp": "lifepo4", "li-4,35 v": "li435", "li435": "li435", "blei": "blei",
                 "lead": "blei", "pb": "blei", "agm": "agm", "agm/ca": "agm", "nizn": "nizn", "lto": "lto",
                 "na-ion": "naion", "naion": "naion", "ram": "ram"}
_FAMILIE = {"nimh": "nickel", "nicd": "nickel", "nicd_nimh": "nickel", "eneloop": "nickel", "liion": "lithium",
            "lipo": "lithium", "li435": "lithium", "lifepo4": "lfp", "blei": "blei", "agm": "blei", "nizn": "nizn",
            "lto": "lto", "naion": "naion", "ram": "ram"}

# Bauformen: Normname → (Länge mm, Durchmesser/Breite mm, Aliase) – Richtwerte nach IEC/üblichen Maßen
# form factors: name → (length mm, diameter/width mm, aliases) – typical values (IEC / common sizes)
BAUFORMEN = {
   "AAAA": (42.5, 8.3, ("LR8D425", "HR8D425")),
   "AAA": (44.5, 10.5, ("HR03", "LR03", "MICRO", "R03")),
   "AA": (50.5, 14.5, ("HR6", "LR6", "MIGNON", "R6", "14500")),
   "C": (50.0, 26.2, ("HR14", "LR14", "BABY", "R14")),
   "D": (61.5, 34.2, ("HR20", "LR20", "MONO", "R20")),
   "9V": (48.5, 26.5, ("6F22", "6LR61", "HR22", "E-BLOCK", "EBLOCK", "6HR61", "PP3")),
   "SUB-C": (43.0, 22.0, ("SC", "SUBC")),
   "4/5AA": (43.0, 14.5, ()), "2/3AA": (28.5, 14.5, ()), "1/2AA": (25.0, 14.5, ()),
   "A": (50.0, 17.0, ()), "4/3A": (67.0, 17.0, ()), "2/3A": (28.5, 17.0, ()), "4/5A": (43.0, 17.0, ()),
   "N": (30.0, 12.0, ("LADY",)),
   "18650": (65.0, 18.0, ()), "21700": (70.0, 21.0, ()), "26650": (65.0, 26.0, ()), "18350": (35.0, 18.0, ()),
   "16340": (34.0, 16.0, ("RCR123A", "RCR123")), "10440": (44.0, 10.0, ()),
}
_BAU_ALIAS = {}
for _n, (_l, _d, _al) in BAUFORMEN.items():
   _BAU_ALIAS[_n] = _n
   for _a in _al:
      _BAU_ALIAS.setdefault(_a, _n)


def chemie_schluessel(x):
   """Chemie aus Zahl (Gerätecode), Schlüssel oder Anzeigename → Schlüssel.
      Chemistry from a number (device code), key or display name → key."""
   if x is None or x == "":
      return ""
   try:
      from .akkukatalog import SCHLUESSEL_VON_TYP
      if isinstance(x, int) or str(x).strip().isdigit():
         return SCHLUESSEL_VON_TYP.get(int(x), "")
   except Exception:
      pass
   s = str(x).strip().lower()
   return _CHEMIE_ALIAS.get(s, s.replace("-", "").replace(" ", ""))


def bauform_norm(text):
   """Bauform aus einem Text erkennen (AA, HR6, Mignon, 18650 …) → Normname oder "". / detect a form factor."""
   t = str(text or "").upper().replace(" ", "")
   if not t:
      return ""
   if t in _BAU_ALIAS:
      return _BAU_ALIAS[t]
   roh = str(text or "").upper()
   for a in sorted(_BAU_ALIAS, key=len, reverse=True):
      if len(a) == 1:
         continue                   # „A“, „C“, „D“, „N“ nur als ganzes Feld / single letters only as whole field
      if re.search(r"(?<![A-Z0-9/])" + re.escape(a) + r"(?![A-Z0-9])", roh):
         return _BAU_ALIAS[a]
   return ""


def _zahl(x):
   """Zahl aus Text (Komma oder Punkt) oder None. / number from text (comma or dot) or None."""
   if x is None or x == "":
      return None
   try:
      return float(str(x).replace(",", "."))
   except ValueError:
      return None


def _chemie_name(code):
   from .alccore import dict_akku_typ
   return dict_akku_typ.get(code, "") if code is not None else ""


def _bauform_katalog(v):
   """Bauform eines Katalogeintrags: Feld bauform bzw. iec; nur ohne beides aus Bezeichnung/Modell (nie aus der id,
   die enthält oft die Kapazität wie „-14500“). / form factor of a catalogue entry (never from the id)."""
   if v.get("bauform") or v.get("iec"):
      return bauform_norm(v.get("bauform") or "") or bauform_norm(v.get("iec") or "")
   return bauform_norm(" ".join(str(v.get(f) or "") for f in ("bezeichnung", "modell")))


# ----------------------------------------------------------------------------------------------- Kandidaten
def kandidaten(quelle="alle"):
   """Eigene Akkutypen (DB) und Katalogeinträge in einer gemeinsamen Form. / own types and catalogue entries."""
   from .alccore import dict_akku_spannung
   aus = []
   if quelle in ("alle", "eigene"):
      try:
         from .akkudb import vorlagen
         for v in vorlagen():
            k = v.keys()
            name = v["name"]
            if str(name).startswith("Gast:"):
               continue
            zellen = v["zellen"] or 0
            text = " ".join(str(v[f] or "") for f in ("name", "hersteller", "typbez", "bauform", "chemie", "notiz")
                            if f in k)
            bt = (v["bauform"] if "bauform" in k else "") or ""
            aus.append(dict(quelle="eigen", id=v["id"], name=name,
                            hersteller=(v["hersteller"] if "hersteller" in k else "") or "",
                            chemie=chemie_schluessel(v["akkutyp"]), chemie_name=_chemie_name(v["akkutyp"]),
                            zellen=zellen, spannung=round(dict_akku_spannung.get(v["akkutyp"], 0) * zellen, 2) or None,
                            kapazitaet=round((v["cnenn"] or 0) * 1000.0) or None,
                            bauform=bauform_norm(bt) if bt else bauform_norm(text), bauform_text=bt,
                            gewicht=None, text=text))
      except Exception:
         _plog.debug("kandidaten: Kandidaten aus eigenen Vorlagen fehlen", exc_info=True)
   if quelle in ("alle", "katalog"):
      try:
         from . import akkukatalog as K
         kat = K.alle()
         for kid in kat["reihe"]:
            v = kat["vorlagen"][kid]
            text = " ".join(str(v.get(f, "")) for f in ("id", "hersteller", "marke", "modell", "bezeichnung",
                                                         "bauform", "iec", "chemie", "akkutyp", "technik", "alias",
                                                         "hinweis"))
            zellen = int(v.get("zellen") or 0)
            ak = v.get("akkutyp") or ""
            aus.append(dict(quelle="katalog", id=kid, name=v.get("bezeichnung") or kid,
                            hersteller=" ".join(x for x in (v.get("hersteller") or "", v.get("marke") or "") if x),
                            chemie=chemie_schluessel(ak), chemie_name=_chemie_name(K.TYP_SCHLUESSEL.get(ak)) or ak,
                            zellen=zellen, spannung=_zahl(v.get("u_nenn_v")), kapazitaet=K.kapazitaet_mah(v) or None,
                            bauform=_bauform_katalog(v), bauform_text=v.get("bauform") or "",
                            gewicht=_zahl(v.get("masse_g")), text=text, quelle_url=v.get("quelle") or ""))
      except Exception:
         _plog.debug("kandidaten: Kandidaten aus dem Katalog fehlen", exc_info=True)
   for k in aus:
      m = BAUFORMEN.get(k["bauform"])
      k["laenge"], k["durchmesser"] = (m[0], m[1]) if m else (None, None)
   return aus


# ----------------------------------------------------------------------------------------------- Bewerten / score
def _abweichung(ist, soll):
   """Abweichung in % vom Sollwert, None wenn nicht berechenbar. / deviation in % from the target, None if not possible."""
   if ist is None or soll in (None, 0):
      return None
   return abs(ist - soll) / abs(soll) * 100.0


def _zahl_punkte(abw, tol):
   """Punkte 0…1: bis 0,5 % Abweichung voll, dann linear bis 0 bei der Toleranz.
      Points 0…1: full up to 0.5 % deviation, then linear down to 0 at the tolerance."""
   if abw is None:
      return 0.0
   return max(0.0, 1.0 - abw / tol) if abw > 0.5 else 1.0


def bewerten(k, q):
   """(quote %, [(merkmal, punkte 0..1, abweichung % oder None)]) eines Kandidaten. / score of one candidate."""
   teile = []
   if q.get("chemie"):
      soll = chemie_schluessel(q["chemie"])
      ist = k["chemie"]
      nickel_misch = {"nicd", "nimh", "eneloop"}
      if ist == soll:
         p = 1.0
      elif (soll == "nicd_nimh" and ist in nickel_misch) or (ist == "nicd_nimh" and soll in nickel_misch) or \
            {soll, ist} == {"nimh", "eneloop"}:
         p = 0.8
      elif _FAMILIE.get(soll) and _FAMILIE.get(soll) == _FAMILIE.get(ist):
         p = 0.5
      else:
         p = 0.0
      teile.append(("chemie", p, None))
   for m in ("spannung", "zellen", "laenge", "durchmesser", "gewicht"):
      soll = _zahl(q.get(m))
      if soll is None:
         continue
      abw = _abweichung(k.get(m), soll)
      teile.append((m, _zahl_punkte(abw, GEWICHTE[m][1]), None if abw is None else round(abw, 1)))
   von, bis = _zahl(q.get("kapazitaet_von")), _zahl(q.get("kapazitaet_bis"))
   if von is not None or bis is not None:
      c = k.get("kapazitaet")
      if von is not None and bis is not None and von > bis:
         von, bis = bis, von
      if c is None:
         teile.append(("kapazitaet", 0.0, None))
      elif (von is None or c >= von) and (bis is None or c <= bis):
         teile.append(("kapazitaet", 1.0, 0.0))
      else:
         grenze = von if (von is not None and c < von) else bis
         abw = _abweichung(c, grenze)
         teile.append(("kapazitaet", _zahl_punkte(abw, GEWICHTE["kapazitaet"][1]), round(abw, 1)))
   if q.get("bauform"):
      soll = bauform_norm(q["bauform"])
      if soll:
         p = 1.0 if k["bauform"] == soll else 0.0
      else:
         p = 1.0 if str(q["bauform"]).lower() in (k["bauform_text"] + " " + k["text"]).lower() else 0.0
      teile.append(("bauform", p, None))
   for m, feld in (("stecker", "text"), ("hersteller", "hersteller"), ("freitext", "text")):
      w = str(q.get(m) or "").strip().lower()
      if not w:
         continue
      heu = (k.get(feld) or "").lower() + ((" " + str(k["name"]).lower()) if m == "freitext" else "")
      woerter = w.split()
      p = sum(1 for x in woerter if x in heu) / len(woerter)
      teile.append((m, p, None))
   if not teile:
      return 0.0, []
   summe = sum(GEWICHTE[m][0] for m, _, _ in teile)
   quote = 100.0 * sum(GEWICHTE[m][0] * p for m, p, _ in teile) / summe
   return round(quote, 1), teile


def suchen(q, quelle="alle", grenze=100, sprache="de"):
   """Rangliste: {treffer: [{quelle, id, name, …, quote, exakt, merkmale:[{merkmal, name, punkte, abweichung}]}],
   anzahl, fehlt}. Exakte zuerst, dann absteigend nach Nähe; 0 % fällt weg.
   ranking list; exact first, then descending by closeness; candidates with 0 % are left out."""
   q = {k: v for k, v in (q or {}).items() if v not in (None, "")}
   if not any(k in q for k in MERKMALE + ("kapazitaet_von", "kapazitaet_bis")):
      return dict(treffer=[], anzahl=0, fehlt=True)
   quelle = quelle if quelle in ("alle", "eigene", "katalog") else "alle"
   from . import archivlinks as ARL
   en = not str(sprache or "de").lower().startswith("de")   # 0.9.1: weitere Sprachen → Englisch
   erg = []
   for k in kandidaten(quelle):
      quote, teile = bewerten(k, q)
      if quote <= 0:
         continue
      erg.append(dict(quelle=k["quelle"], id=k["id"], name=k["name"], hersteller=k["hersteller"],
                      chemie=k["chemie"], chemie_name=k["chemie_name"], zellen=k["zellen"], spannung_v=k["spannung"],
                      kapazitaet_mah=k["kapazitaet"], bauform=k["bauform"] or k["bauform_text"],
                      gewicht_g=k["gewicht"], quote=quote, exakt=quote >= 99.95,
                      merkmale=[dict(merkmal=m, name=NAMEN[m][1 if en else 0], punkte=round(p, 3), abweichung=a)
                                for m, p, a in teile],
                      # Mac-App 0.9.2: ergänzend Quellen-Link und Archivkopie (nur Katalog, sonst leer)
                      # 0.9.2: additionally source link and archived copy (catalogue only, else empty)
                      **ARL.api_felder(k.get("quelle_url"), sprache)))
   erg.sort(key=lambda e: (-e["quote"], 0 if e["quelle"] == "eigen" else 1, str(e["name"]).lower()))
   return dict(treffer=erg[:max(1, min(int(grenze or 100), 500))], anzahl=len(erg), fehlt=False)
