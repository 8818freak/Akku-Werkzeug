# -*- coding: utf-8 -*-
# Mac-App 0.8.8: Akkutyp und Akku anlegen ohne Bildschirm – für Webseite (/akku-neu), Handy-App und API
# (Recht „akkus“). Danach auf Wunsch „Etikett drucken?“ über den vorhandenen Etikettweg (drucken.py).
# Mac app 0.8.8: create battery types and batteries without a screen – for the web page, the phone app and the
# API (right "akkus"); afterwards optionally "print label?" through the existing label path.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
from . import texte as T
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import re
import sqlite3

from .alccore import dict_akku_typ, dict_akku_typ_lang

# gespeicherte Bauform-Werte (Vorschläge, frei eingebbar) / stored form-factor values (suggestions, free input)
BAUFORMEN = T.kennung(["AA (Mignon)", "AAA (Micro)", "C (Baby)", "D (Mono)", "9V-Block", "Sub-C", "AAAA", "Knopfzelle",
             "Akkupack", "Bleiakku", "F", "LA", "4/5A", "4/3A", "4/3FA", "4/5SubC", "LIR2032", "18650", "21700",
             "26650", "38120", "Prismatisch", "Pouch", "LFP-Block", "Pb-Block", "Pb-Starter", "Pb-Motorrad",
             "Pb-Zelle rund"])
_DATUM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _db():
   from .akkudb import db
   return db()


def _text(d, n, laenge):
   return str(d.get(n) or "").strip()[:laenge]


def _zahl(x):
   """Formularwert → float oder None (Komma erlaubt); sonst ValueError.
      Form value → float or None (comma allowed); otherwise ValueError."""
   if x is None or x == "":
      return None
   try:
      return float(str(x).replace(",", "."))
   except ValueError:
      raise ValueError(T.t("vm093k.da_081", "de") % x)


def auswahl(sprache=None, treiber=None):
   """Alles, was ein Anlege-Formular braucht: Akkutypen (Vorlagen), Chemien, Profile, Bauformen, nächste freie
   Nummer und die Etikett-Einstellungen; Mac-App 0.9.2 dazu die Vorlagen „schnell anlegen“ (schnellvorlagen.py) in
   der Sprache des Aufrufers, gesperrt je nach den bekannten Ladegeräten (treiber = Treiberschlüssel).
   everything a create form needs; 0.9.2 also the quick templates in the caller's language, locked depending on
   the known chargers (treiber = driver keys)."""
   from .akkudb import vorlagen, naechste_freie
   from . import empfehlung as EMP, etiketten_wahl as EW
   typen = []
   for v in vorlagen():
      if str(v["name"]).startswith("Gast:"):
         continue
      typen.append(dict(id=v["id"], kennung=v["kennung"] if "kennung" in v.keys() else "", name=v["name"],
                        akkutyp=v["akkutyp"], akkutyp_name=dict_akku_typ.get(v["akkutyp"], "?"), zellen=v["zellen"],
                        cnenn=v["cnenn"], hersteller=v["hersteller"] or "", typbez=v["typbez"] or "",
                        bauform=v["bauform"] or "",
                        # Mac-App 0.9.3: Merkmal Flachkopf des Typs (der Akku erbt es) / flat-top attribute of the type
                        flachkopf=bool(v["flachkopf"]) if "flachkopf" in v.keys() else False))
   return dict(typen=typen,
               akkutypen={str(k): dict_akku_typ_lang.get(k, n) for k, n in dict_akku_typ.items()},
               # Mac-App 0.9.2: „feste Werte“ jetzt auch hier (Formulare haben Stromfelder, Vorlagen „schnell anlegen“)
               # 0.9.2: "fixed values" now here too (forms have current fields, quick templates)
               profile={k: n for k, n in EMP.PROFILE},
               bauformen=BAUFORMEN, naechste_nummer=naechste_freie(),
               schnellvorlagen=_schnell(sprache, treiber),
               etikett=dict(frage=EW.nach_anlegen(), ungerade=EW.ungerade_regel(), warteschlange=EW.anzahl()))


def _schnell(sprache, treiber):
   """Mac-App 0.9.2: Vorlagen „schnell anlegen“ mit Gruppen für Formulare (Fehler → leere Liste, Formular geht
   trotzdem). / 0.9.2: quick templates with groups for forms (errors → empty list, the form still works)."""
   from . import schnellvorlagen as SV
   try:
      return dict(vorlagen=SV.liste(sprache, treiber), gruppen=[dict(id=g, text=t) for g, t in SV.gruppen(sprache)])
   except Exception:
      _plog.exception("_schnell: Vorlagenliste bliebe unbemerkt leer")
      return dict(vorlagen=[], gruppen=[])


def typ_anlegen(d):
   """Neuen Akkutyp (Vorlage) anlegen. Pflicht: name, akkutyp, zellen, cnenn. Ströme ohne Angabe nach Profil (die
   Ladeempfehlung rechnet ohnehin je Gerät neu). Liefert dict(id, kennung, name).
   create a battery type; required: name, akkutyp, zellen, cnenn. Returns dict(id, kennung, name)."""
   from . import empfehlung as EMP
   name = _text(d, "name", 80)
   if not name:
      raise ValueError(T.t("vm093k.da_082", "de"))
   if name.startswith("Gast:"):
      raise ValueError(T.t("vm093k.da_083", "de"))
   try:
      akkutyp = int(d.get("akkutyp"))
      zellen = int(d.get("zellen"))
   except (TypeError, ValueError):
      raise ValueError(T.t("vm093k.da_084", "de"))
   cnenn = _zahl(d.get("cnenn"))
   if akkutyp not in dict_akku_typ:
      raise ValueError(T.t("vm093k.da_085", "de") % akkutyp)
   if not 1 <= zellen <= 40:
      raise ValueError(T.t("vm093k.da_086", "de"))
   if cnenn is None or not 0.01 <= cnenn <= 500:
      raise ValueError(T.t("vm093k.da_071", "de"))
   profil = str(d.get("profil") or "normal")
   # Mac-App 0.9.2: „fest“ nur mit beiden Strömen (sonst gäbe es keine Werte) / "fixed" only with both currents
   if profil not in dict(EMP.PROFILE) or (profil == "fest" and not (d.get("ilad") and d.get("ientl"))):
      profil = "normal"
   fam = EMP.familie(dict(akkutyp=akkutyp, chemie=_text(d, "chemie", 40)))
   if fam in ("li", "blei") and not d.get("profil"):
      profil = "schonend"
   ilad, ientl = _zahl(d.get("ilad")), _zahl(d.get("ientl"))
   # vorsichtige Vorgabe 0,1 C, wenn nichts angegeben ist / cautious default 0.1 C
   ilad = round(cnenn * 0.1, 3) if not ilad else ilad
   ientl = round(cnenn * 0.1, 3) if not ientl else ientl
   if ilad > 2 * cnenn or ientl > 2 * cnenn or ilad <= 0 or ientl <= 0:
      raise ValueError(T.t("vm093k.da_072", "de"))
   werte = (name, akkutyp, zellen, cnenn, ilad, ientl, _text(d, "notiz", 400), _text(d, "hersteller", 80),
            _text(d, "typbez", 80), _text(d, "bauform", 40), _text(d, "chemie", 40), profil)
   try:
      with _db() as c:
         cur = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,notiz,hersteller,typbez,bauform,"
                         "chemie,profil) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", werte)
         vid = cur.lastrowid
         c.execute("UPDATE vorlagen SET lsd=? WHERE id=?", (1 if d.get("lsd") else 0, vid))
         # Mac-App 0.9.3: Flachkopf (ohne Pluspol-Nippel), z. B. aus der Schnellvorlage „… Flachkopf“
         # 0.9.3: flat top (no positive nub), e.g. from the quick template "… flat top"
         c.execute("UPDATE vorlagen SET flachkopf=? WHERE id=?", (_flachkopf_typ(d.get("flachkopf")), vid))
         r = c.execute("SELECT kennung FROM vorlagen WHERE id=?", (vid,)).fetchone()
   except sqlite3.IntegrityError:
      raise ValueError(T.t("vm093k.da_073", "de") % name)
   return dict(id=vid, kennung=(r[0] if r else "") or "", name=name)


def _flachkopf_typ(x):
   """Mac-App 0.9.3: Flachkopf-Wert für den Akkutyp (0/1; leer = 0). / flat-top value for the type (0/1)."""
   from . import flachkopf as FK
   return FK.eingabe(x) or 0


def _vorlage_id(d):
   """Ermittelt die Akkutyp-ID aus vorlage_id oder Kennung/Name; fehlt sie, gibt es eine ValueError.
      Finds the battery type id from vorlage_id or code/name; if it is missing a ValueError is raised."""
   with _db() as c:
      if d.get("vorlage_id") not in (None, ""):
         try:
            vid = int(d.get("vorlage_id"))
         except (TypeError, ValueError):
            raise ValueError(T.t("vm093k.da_074", "de"))
         if c.execute("SELECT 1 FROM vorlagen WHERE id=?", (vid,)).fetchone():
            return vid
      k = str(d.get("vorlage_kennung") or d.get("vorlage") or "").strip()
      if k:
         r = c.execute("SELECT id FROM vorlagen WHERE kennung=? OR name=?", (k, k)).fetchone()
         if r:
            return r[0]
   raise ValueError(T.t("vm093k.da_075", "de"))


def akku_anlegen(d, wer=""):
   """Neuen eigenen Akku anlegen. Pflicht: Akkutyp (vorlage_id oder vorlage_kennung). Nummer ohne Angabe = niedrigste
   freie. Liefert dict(nummer, vorlage). / create an own battery; number defaults to the lowest free one."""
   from .akkudb import nummer_belegt, naechste_freie, ereignis, akku
   from . import gast as G
   vid = _vorlage_id(d)
   nr = _text(d, "nummer", 20) or naechste_freie()
   if G.ist_gastnummer(nr):
      raise ValueError(T.t("vm093k.da_076", "de"))
   if not re.fullmatch(r"[A-Za-z0-9ÄÖÜäöüß._/-]{1,20}", nr):
      raise ValueError(T.t("vm093k.da_077", "de"))
   doppelt = nummer_belegt(nr)
   if doppelt:
      raise ValueError(T.t("vm093k.da_078", "de") % (
         nr, doppelt, naechste_freie()))
   heute = datetime.date.today().isoformat()
   datum = _text(d, "datum", 10) or heute
   kauf = _text(d, "kaufdatum", 10)
   for x in (datum, kauf):
      if x and not _DATUM.match(x):
         raise ValueError(T.t("vm093k.da_079", "de"))
   preis = _zahl(d.get("preis"))
   from . import flachkopf as FK
   fk = FK.eingabe(d.get("flachkopf"))        # Mac-App 0.9.3: None = wie Akkutyp / None = like the type
   try:
      with _db() as c:
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id,herkunft,notiz,datum) VALUES(?,?,?,?,?,?)",
                   (nr, _text(d, "bezeichnung", 80), vid, _text(d, "herkunft", 80), _text(d, "notiz", 400), datum))
         c.execute("UPDATE akkus SET kaufdatum=?, haendler=?, preis=? WHERE nummer=?",
                   (kauf, _text(d, "haendler", 80), preis, nr))
         c.execute("UPDATE akkus SET flachkopf=? WHERE nummer=?", (fk, nr))
   except sqlite3.IntegrityError:
      raise ValueError(T.t("vm093k.da_080", "de") % nr)
   # gespeichert deutsch (Lebenslauf) / stored in German
   ereignis(nr, None, "info", T.t("c_akku_anlegen.angelegt_ueber", "de") % wer if wer
            else T.t("c_akku_anlegen.angelegt", "de"))
   a = akku(nr)
   return dict(nummer=nr, vorlage=a["vname"] if a else "", flachkopf=FK.von_zeile(a) if a else False)


def etikett_info(darf_drucken, drucken_an):
   """Für die Antwort nach dem Anlegen: soll gefragt werden, und geht Drucken hier überhaupt?
   for the reply after creating: ask?, and is printing possible at all?"""
   from . import etiketten_wahl as EW
   from .texte import KText
   grund = ""
   if not drucken_an:
      grund = KText("aufr0931.api_drucken_aus")        # Mac-App 0.9.3.1: Katalog statt fest / catalogue
   elif not darf_drucken:
      grund = T.t("c_api_texte.recht_etiketten_drucken_fehlt", "de")
   return dict(frage=EW.nach_anlegen(), moeglich=not grund, grund=grund, ungerade=EW.ungerade_regel(),
               warteschlange=EW.anzahl())
