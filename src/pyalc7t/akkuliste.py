# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): Akkuliste sortieren und filtern, Akku-Detail, Einsatzort – im Mac-Dienst gerechnet,
# damit Desktop, Webseite und App dasselbe Ergebnis zeigen. Ohne Qt (läuft auch auf dem Pi).
# Mac app 0.8.10 (0.9 part 2): sort and filter the battery list, battery detail, place of use – computed in the Mac
# service so desktop, web page and app show the same result. No Qt (also runs on the Pi).
#
# Sortierschlüssel / sort keys: SORTIERUNG (nummer, name, akkutyp, chemie, kapazitaet, zustand, ri, zyklen, alter,
#   letzter, faellig, einsatzort); Richtung „auf“/„ab“. Leere Werte stehen immer am Ende. / empty values always last.
# Filter (dict) / filters: chemie, akkutyp, zustand (g0..g3|keine), faellig (ja|ueberfaellig|bald),
#   im_geraet (ja|ladegeraet|einsatz|frei), herkunft (eigen|gast|alle), ausgemustert (0|1), einsatzort (Text, „-“ =
#   ohne), suche (alle Wörter). Textform für die API: „chemie:NiMH;zustand:g2;faellig:ja“.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import sqlite3
import datetime
import json
import os
import threading

SORTIERUNG = ("nummer", "name", "akkutyp", "chemie", "kapazitaet", "zustand", "ri", "zyklen", "alter", "letzter",
              "faellig", "einsatzort")
FILTER = ("chemie", "akkutyp", "zustand", "faellig", "im_geraet", "herkunft", "ausgemustert", "einsatzort", "suche")
UEBERFAELLIG_TAGE = 7          # „überfällig“ = mehr als 7 Tage über dem Termin / more than 7 days past the date
STANDARD = {"sort": "nummer", "richtung": "auf", "filter": {}}


# ----------------------------------------------------------------------------------------------- Filtertext
def filter_lesen(text):
   """Filtertext „chemie:NiMH;zustand:g2“ → dict (unbekannte Schlüssel fallen weg).
   EN: turns the filter text into a dict (unknown keys are dropped)."""
   d = {}
   for teil in str(text or "").split(";"):
      if ":" not in teil:
         continue
      k, v = teil.split(":", 1)
      k, v = k.strip().lower(), v.strip()
      if k in FILTER and v:
         d[k] = v[:80]
   return d


def filter_text(d):
   return ";".join("%s:%s" % (k, str(v).replace(";", ",")) for k, v in sorted((d or {}).items())
                   if k in FILTER and str(v) != "")


# ----------------------------------------------------------------------------------------------- Hilfen / helpers
def _zeit(s):
   """Zeittext (mehrere Formate, mit/ohne Uhrzeit) → datetime oder None. / time text in several formats → datetime."""
   for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
      try:
         return datetime.datetime.strptime(str(s)[:19], f)
      except (ValueError, TypeError):
         continue
   return None


def _chemie_name(code):
   from .alccore import dict_akku_typ
   return dict_akku_typ.get(code, "") if code is not None else ""


def _in_ladegeraeten(bild):
   """{nummer: "Gerätename · Kanal n"} aus dem Statusabbild. / {number: "device · channel n"} from the snapshot."""
   aus = {}
   for g in (bild or {}).get("geraete", []):
      for k in g.get("kanaele", []):
         nr = k.get("akku")
         if nr and k.get("statuscode", 0) in (1, 2, 3, 4, 5, 6):
            aus[str(nr)] = (g.get("name") or g.get("modell") or g.get("id") or "", k.get("nr"), k.get("statuscode"))
   return aus


def _einsatzgeraete(c):
   """{nummer: (gerätename, standort, von)} der offenen Einsatz-Zuordnungen (ohne Ende).
   EN: {number: (appliance, location, since)} of the open assignments (without an end)."""
   try:
      rows = c.execute("""SELECT e.nummer, g.name, g.standort, e.von FROM einsatz e
                          JOIN einsatzgeraete g ON g.id=e.geraet_id WHERE COALESCE(e.bis,'')=''""").fetchall()
   except (sqlite3.Error, OSError):
      _plog.exception("_einsatzgeraete")
      return {}
   return {r["nummer"]: (r["name"] or "", r["standort"] or "", r["von"] or "") for r in rows}


def _faelligkeiten(jetzt):
   """{nummer: (datum, art, aufgabe_name)} – die früheste fällige oder bald fällige Aufgabe je Akku.
   EN: {number: (date, kind, task name)} – the earliest due or soon-due task per battery."""
   aus = {}
   try:
      from . import erinnerung as ERI
      for f in ERI.faellige(jetzt):
         d = f.get("faellig")
         alt = aus.get(f["nummer"])
         if alt is None or (d and (alt[0] is None or d < alt[0])):
            art = f["art"]
            if art == "faellig" and d and (jetzt - d).days > UEBERFAELLIG_TAGE:
               art = "ueberfaellig"
            aus[f["nummer"]] = (d, art, f.get("aufgabe_name") or f.get("aufgabe") or "", f.get("text") or "")
   except Exception:
      _plog.exception("_faelligkeiten: Fälligkeiten fehlen still in der Liste")
   return aus


def _ri_mohm(e, zellen):
   """Innenwiderstand je Akku (mΩ, Median der letzten drei Schätzungen) aus der Bewertung.
   EN: internal resistance of the battery (mΩ, median of the last three estimates) from the rating."""
   w = [x[2] for x in ((e or {}).get("widerstaende") or [])][-3:]
   if not w:
      return None
   return round(sorted(w)[len(w) // 2] * 1000.0, 0)


# ----------------------------------------------------------------------------------------------- Liste / list
def zeilen(bild=None, jetzt=None, mit_gesundheit=True):
   """Alle Akkus mit allen Listenwerten (ungefiltert). / all batteries with all list values (unfiltered)."""
   from .akkudb import db
   jetzt = jetzt or datetime.datetime.now()
   with db() as c:
      sp = {r[1] for r in c.execute("PRAGMA table_info(akkus)")}

      def spalte(n, vorgabe="''"):
         return "COALESCE(a.%s,%s)" % (n, vorgabe) if n in sp else vorgabe
      rows = c.execute("""
         SELECT a.nummer, a.bezeichnung, a.herkunft, a.notiz, a.datum, COALESCE(a.ausgemustert,0) AS ausgemustert,
            %s AS gast, %s AS besitzer, %s AS einsatzort, %s AS kaufdatum,
            v.id AS vid, v.name AS vname, v.hersteller, v.typbez, v.bauform, v.akkutyp, v.zellen, v.cnenn,
            a.flachkopf AS flachkopf, v.flachkopf AS vflachkopf,
            (SELECT ende FROM vorgaenge g WHERE g.nummer=a.nummer ORDER BY id DESC LIMIT 1) AS ende,
            (SELECT programm FROM vorgaenge g WHERE g.nummer=a.nummer ORDER BY id DESC LIMIT 1) AS prog,
            (SELECT COUNT(*) FROM vorgaenge g WHERE g.nummer=a.nummer AND COALESCE(g.geladen,0) > 0) AS zyklen,
            (SELECT entladen FROM vorgaenge g WHERE g.nummer=a.nummer AND g.entladen >= 0.05
               AND COALESCE(g.ergebnis,'') NOT LIKE 'Abbruch%%' AND COALESCE(g.ergebnis,'') NOT LIKE 'von Hand%%'
               AND g.programm IN ('Entladen','Entladen/Laden','Test','Zyklisch') ORDER BY id DESC LIMIT 1) AS cmess
         FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id""" % (
         spalte("gast", "0"), spalte("besitzer"), spalte("einsatzort"), spalte("kaufdatum"))).fetchall()
      einsatz = _einsatzgeraete(c)
   lade = _in_ladegeraeten(bild)
   faellig = _faelligkeiten(jetzt)
   from . import flachkopf as FK
   erg = []
   for r in rows:
      nr = r["nummer"]
      cnenn = r["cnenn"] or 0
      x = dict(nummer=nr, bezeichnung=r["bezeichnung"] or "", akkutyp=r["vname"] or "", akkutyp_id=r["vid"],
               hersteller=r["hersteller"] or "", typbez=r["typbez"] or "", bauform=r["bauform"] or "",
               chemie_code=r["akkutyp"], chemie=_chemie_name(r["akkutyp"]), zellen=r["zellen"],
               cnenn_ah=cnenn or None, kapazitaet_gemessen_ah=r["cmess"],
               zustand_prozent=(round(100.0 * r["cmess"] / cnenn) if r["cmess"] and cnenn else None),
               zyklen=r["zyklen"] or 0, gast=bool(r["gast"]), besitzer=r["besitzer"] or "",
               ausgemustert=bool(r["ausgemustert"]), angelegt=r["datum"] or "", kaufdatum=r["kaufdatum"] or "",
               letzte_nutzung=r["ende"] or "", letztes_programm=r["prog"] or "", einsatzort=r["einsatzort"] or "",
               herkunft=r["herkunft"] or "", notiz=r["notiz"] or "")
      # Mac-App 0.9.4: letztes Programm zusätzlich herstellerneutral und als stabiler Schlüssel; letztes_programm
      # bleibt der gespeicherte Name (Schnittstelle unverändert). / 0.9.4: last program also neutral and as a stable
      # key; letztes_programm stays the stored name (interface unchanged).
      from . import programmnamen as _PN094
      x.update(letztes_programm_schluessel=_PN094.schluessel(x["letztes_programm"]) or "",
               letztes_programm_neutral=_PN094.gespeichert_anzeige(x["letztes_programm"], "de"))
      # Mac-App 0.9.3: Merkmal Flachkopf (wirksam, eigener Wert, Wert des Typs) / flat-top attribute
      x.update(FK.api_felder(r))
      d = _zeit(r["kaufdatum"]) or _zeit(r["datum"])
      x["alter_jahre"] = round((jetzt - d).days / 365.25, 2) if d else None
      eg = einsatz.get(nr)
      x["einsatzgeraet"] = eg[0] if eg else ""
      x["einsatzgeraet_standort"] = eg[1] if eg else ""
      lg = lade.get(nr)
      if lg:
         x["im_geraet"] = dict(art="ladegeraet", geraet=lg[0], kanal=lg[1], statuscode=lg[2])
      elif eg:
         x["im_geraet"] = dict(art="einsatz", geraet=eg[0], standort=eg[1], seit=eg[2])
      else:
         x["im_geraet"] = None
      f = faellig.get(nr)
      x["faellig"] = dict(datum=f[0].strftime("%Y-%m-%dT%H:%M") if f[0] else None, art=f[1], aufgabe=f[2],
                          text=f[3]) if f else None
      x["gesundheit"] = None
      x["ri_mohm"] = None
      if mit_gesundheit:
         try:
            from . import gesundheit as GES
            st, wort, farbe, e = GES.kurzbewertung(nr)
            keine = not (e or {}).get("vorgaenge")
            x["gesundheit"] = dict(stufe=st, wort=wort, farbe=farbe, keine_daten=keine,
                                   klasse="gx" if keine else "g%d" % st)
            x["ri_mohm"] = _ri_mohm(e, r["zellen"])
         except Exception:
            _plog.debug("zeilen: Kurzbewertung je Akku (in Schleife, nur debug)", exc_info=True)
      erg.append(x)
   return erg


def _passt_suche(x, t):
   """Paßt der Suchtext auf eines der Textfelder des Akkus? / does the search text match a text field of the battery?"""
   from .akkudb import _passt
   return _passt(t, x["nummer"], x["bezeichnung"], x["akkutyp"], x["hersteller"], x["typbez"], x["bauform"],
                 x["herkunft"], x["notiz"], x["besitzer"], x["einsatzort"], x["einsatzgeraet"], x["chemie"])


def filtern(liste, f):
   """Filter anwenden (dict wie FILTER); ausgemusterte und Gastakkus nur auf Wunsch.
   EN: applies the filters (dict like FILTER); retired and guest batteries only on request."""
   f = dict(f or {})
   aus = []
   herkunft = f.get("herkunft", "eigen")
   mit_aus = str(f.get("ausgemustert", "0")) in ("1", "ja", "true")
   for x in liste:
      if x["ausgemustert"] and not mit_aus:
         continue
      if herkunft == "eigen" and x["gast"]:
         continue
      if herkunft == "gast" and not x["gast"]:
         continue
      c = f.get("chemie")
      if c and not (c == str(x["chemie_code"]) or c.lower() == x["chemie"].lower()):
         continue
      t = f.get("akkutyp")
      if t and not (t == str(x["akkutyp_id"]) or t.lower() == x["akkutyp"].lower()):
         continue
      z = f.get("zustand")
      if z:
         g = x.get("gesundheit")
         klasse = (g or {}).get("klasse", "gx")
         if z in ("keine", "gx"):
            if klasse != "gx":
               continue
         elif z != klasse:
            continue
      fa = f.get("faellig")
      if fa:
         art = (x.get("faellig") or {}).get("art")
         if fa == "ja" and art not in ("faellig", "ueberfaellig"):
            continue
         if fa == "ueberfaellig" and art != "ueberfaellig":
            continue
         if fa == "bald" and art != "bald":
            continue
      ig = f.get("im_geraet")
      if ig:
         art = (x.get("im_geraet") or {}).get("art")
         if ig == "ja" and not art:
            continue
         if ig in ("ladegeraet", "einsatz") and art != ig:
            continue
         if ig == "frei" and art:
            continue
      eo = f.get("einsatzort")
      if eo:
         ort = (x["einsatzort"] + " " + x["einsatzgeraet"]).strip().lower()
         if eo == "-":
            if ort:
               continue
         elif eo.lower() not in ort:
            continue
      s = f.get("suche")
      if s and not _passt_suche(x, s):
         continue
      aus.append(x)
   return aus


def _schluessel(x, sort):
   """Sortierwert eines Akkus für den Schlüssel sort (None = leer). / the sort value of a battery (None = empty)."""
   from .akkudb import _nr_sort
   if sort == "nummer":
      return _nr_sort(x["nummer"])
   if sort == "name":
      return (x["bezeichnung"] or x["akkutyp"]).lower() or None
   if sort == "akkutyp":
      return x["akkutyp"].lower() or None
   if sort == "chemie":
      return x["chemie"].lower() or None
   if sort == "kapazitaet":
      return x["cnenn_ah"]
   if sort == "zustand":
      return x["zustand_prozent"]
   if sort == "ri":
      return x["ri_mohm"]
   if sort == "zyklen":
      return x["zyklen"]
   if sort == "alter":
      return x["alter_jahre"]
   if sort == "letzter":
      return x["letzte_nutzung"] or None
   if sort == "faellig":
      f = x.get("faellig")
      return (f.get("datum") or "0000") if f else None
   if sort == "einsatzort":
      return (x["einsatzort"] or x["einsatzgeraet"]).lower() or None
   return _nr_sort(x["nummer"])


def sortieren(liste, sort="nummer", richtung="auf"):
   """Stabil sortieren; leere Werte immer am Ende; Gleichstand nach Nummer.
   EN: stable sort; empty values are always last; ties are sorted by number."""
   from .akkudb import _nr_sort
   sort = sort if sort in SORTIERUNG else "nummer"
   ab = str(richtung).lower() in ("ab", "desc", "absteigend")
   voll = [x for x in liste if _schluessel(x, sort) is not None]
   leer = [x for x in liste if _schluessel(x, sort) is None]
   voll.sort(key=lambda x: _nr_sort(x["nummer"]))
   voll.sort(key=lambda x: _schluessel(x, sort), reverse=ab)
   leer.sort(key=lambda x: _nr_sort(x["nummer"]))
   return voll + leer


def liste(sort="nummer", richtung="auf", filter=None, grenze=500, ab=0, bild=None, mit_gesundheit=True, jetzt=None):
   """Sortierte, gefilterte Akkuliste als Seite (ab, grenze) mit der Gesamtzahl.
   EN: the sorted, filtered battery list as a page (ab, grenze) with the total count."""
   alle_ = zeilen(bild, jetzt, mit_gesundheit)
   gef = sortieren(filtern(alle_, filter), sort, richtung)
   seite = gef[ab:ab + grenze]
   if not mit_gesundheit:
      # wie bis 0.8.9: mit gesundheit=0 fehlt das Feld ganz / as up to 0.8.9: field absent with gesundheit=0
      seite = [{k: v for k, v in x.items() if k != "gesundheit"} for x in seite]
   return dict(akkus=seite, gesamt=len(gef), alle=len(alle_), ab=ab, grenze=grenze,
               sort=sort if sort in SORTIERUNG else "nummer", richtung="ab" if str(richtung) in ("ab", "desc") else "auf",
               filter=dict(filter or {}), auswahl=auswahl(alle_))


def auswahl(alle_):
   """Werte für die Filterauswahl (Chemie, Akkutypen, Einsatzorte). / values for the filter choices."""
   ch = sorted({(x["chemie_code"], x["chemie"]) for x in alle_ if x["chemie"]}, key=lambda c: c[1].lower())
   ty = sorted({(x["akkutyp_id"], x["akkutyp"]) for x in alle_ if x["akkutyp"]}, key=lambda c: c[1].lower())
   return dict(chemie=[dict(code=c, name=n) for c, n in ch], akkutypen=[dict(id=i, name=n) for i, n in ty],
               einsatzorte=einsatzorte(alle_))


# ----------------------------------------------------------------------------------------------- Einsatzort
def einsatzorte(alle_=None):
   """Bisherige Einsatzorte (häufigste zuerst) als Vorschläge. / previous places of use (most frequent first)."""
   from .akkudb import db
   zaehler = {}
   if alle_ is None:
      with db() as c:
         try:
            rows = [r[0] for r in c.execute("SELECT einsatzort FROM akkus WHERE COALESCE(einsatzort,'')<>''")]
         except (sqlite3.Error, OSError):
            _plog.debug("einsatzorte", exc_info=True)
            rows = []
         try:
            rows += [r[0] for r in c.execute("SELECT name FROM einsatzgeraete")]
         except sqlite3.Error:
            _plog.debug("einsatzorte", exc_info=True)
   else:
      rows = [x["einsatzort"] for x in alle_ if x["einsatzort"]]
      from .akkudb import db as _db
      with _db() as c:
         try:
            rows += [r[0] for r in c.execute("SELECT name FROM einsatzgeraete")]
         except sqlite3.Error:
            _plog.debug("einsatzorte", exc_info=True)
   for o in rows:
      o = str(o or "").strip()
      if o:
         zaehler[o] = zaehler.get(o, 0) + 1
   return [o for o, _ in sorted(zaehler.items(), key=lambda kv: (-kv[1], kv[0].lower()))][:200]


def einsatzort_setzen(nummer, ort, wer=""):
   """Einsatzort eines Akkus ändern (mit Logbuch-Eintrag). / changes the place of use of a battery (with a log entry)."""
   from .akkudb import db, akku, ereignis
   ort = " ".join(str(ort or "").split())[:120]
   a = akku(nummer)
   if a is None:
      raise ValueError(T.KText("c_akkuliste.akku_unbekannt"))
   alt = (a["einsatzort"] if "einsatzort" in a.keys() else "") or ""
   if alt == ort:
      return ort
   with db() as c:
      c.execute("UPDATE akkus SET einsatzort=? WHERE nummer=?", (ort, nummer))
   try:
      ereignis(nummer, None, "notiz", (T.KText("vm093f.lb_einsatzort") % ort if ort else T.KText("vm093f.lb_einsatzort_weg")) +
               (" (%s)" % wer if wer else ""))
   except Exception:
      _plog.exception("einsatzort_setzen: Logbuchnotiz geht verloren")
   return ort


def wo(text, bild=None):
   """„Wo steckt Akku X / was steckt in Gerät Y“: Akku-Treffer (Nummer) und Ort-Treffer (Einsatzort/Einsatzgerät).
   "where is battery X / what is in appliance Y": battery hits (number) and place hits."""
   from .akkudb import akku
   text = str(text or "").strip()
   if not text:
      return dict(akku=None, orte=[])
   alle_ = zeilen(bild, mit_gesundheit=False)
   nr = None
   if akku(text) is not None:
      nr = text
   else:
      try:
         from . import scan
         r = scan.aufloesen(text)
         if r.get("art") == "akku" and r.get("nummer"):
            nr = r["nummer"]
      except Exception:
         _plog.debug("wo: Scan-Auflösung optional", exc_info=True)
   treffer = None
   if nr:
      x = next((x for x in alle_ if x["nummer"] == nr), None)
      if x:
         treffer = dict(nummer=nr, bezeichnung=x["bezeichnung"], einsatzort=x["einsatzort"],
                        einsatzgeraet=x["einsatzgeraet"], im_geraet=x["im_geraet"])
   t = text.lower()
   orte = {}
   for x in alle_:
      if x["ausgemustert"]:
         continue
      for ort in (x["einsatzort"], x["einsatzgeraet"]):
         if ort and t in ort.lower():
            orte.setdefault(ort, []).append(dict(nummer=x["nummer"], bezeichnung=x["bezeichnung"]))
   return dict(akku=treffer, orte=[dict(ort=o, akkus=v) for o, v in sorted(orte.items(), key=lambda kv: kv[0].lower())])


# ----------------------------------------------------------------------------------------------- Detail
def detail(nummer, bild=None, sprache="de"):
   """Alles zur Akku-Detailseite: Stammdaten, Zustand, Vorgänge, Kurve des letzten Vorgangs, Erinnerungen, Einsatz.
   everything for the battery detail page: basic data, condition, processes, last curve, reminders, use."""
   from .akkudb import db, akku
   from . import texte as T
   a = akku(nummer)
   if a is None:
      return None
   x = next((z for z in zeilen(bild) if z["nummer"] == nummer), None) or {}
   keys = a.keys()
   with db() as c:
      vrows = c.execute("""SELECT id, kanal, programm, start, ende, geladen, entladen, umax, umin, ergebnis, messdatei,
                           %s AS energie_wh FROM vorgaenge WHERE nummer=? ORDER BY id DESC LIMIT 50""" % (
         "energie_wh" if "energie_wh" in {r[1] for r in c.execute("PRAGMA table_info(vorgaenge)")} else "NULL"),
                        (nummer,)).fetchall()
      einsatz = []
      try:
         einsatz = [dict(geraet=r["name"] or "", standort=r["standort"] or "", von=r["von"] or "", bis=r["bis"] or "")
                    for r in c.execute("""SELECT e.von, e.bis, g.name, g.standort FROM einsatz e LEFT JOIN
                                           einsatzgeraete g ON g.id=e.geraet_id WHERE e.nummer=? ORDER BY e.id DESC""",
                                       (nummer,))]
      except (sqlite3.Error, IndexError):
         _plog.debug("detail", exc_info=True)
   en = T.sprache_pruefen(sprache) != "de"         # 0.9.1: weitere Sprachen → Englisch

   def tr(s):
      return T.uebersetzen(s, "en") if en and isinstance(s, str) else s
   from .api_texte import PROGRAMME_EN
   vorgaenge = [dict(id=r["id"], kanal=r["kanal"], programm=(PROGRAMME_EN.get(r["programm"], r["programm"]) if en
                                                              else r["programm"]) or "",
                     start=r["start"] or "", ende=r["ende"] or "", geladen_ah=r["geladen"], entladen_ah=r["entladen"],
                     umax_v=r["umax"], umin_v=r["umin"], energie_wh=r["energie_wh"], ergebnis=tr(r["ergebnis"] or ""),
                     kurve=bool(r["messdatei"] and os.path.exists(r["messdatei"]))) for r in vrows]
   # Mac-App 0.9.4: herstellerneutraler Programmname (nur ERGÄNZT; „programm“ bleibt der gespeicherte Name, alte
   # Bezeichnungen werden zugeordnet). / 0.9.4: neutral program name (ADDED only; old names are mapped).
   from . import programmnamen as _PN094
   for v, r in zip(vorgaenge, vrows):
      v["programm_schluessel"] = _PN094.schluessel(r["programm"]) or ""
      v["programm_neutral"] = _PN094.gespeichert_anzeige(r["programm"], "en" if en else "de")
   # Mac-App 0.9.1: Umax/Umin nur aus Punkten unter Last (ohne Leerlauf-/Abklemmspitzen), aus der Meßdatei;
   # die Datenbank bleibt unverändert. / Umax/Umin from load points only (from the file); DB unchanged.
   from . import kurvenachse as KA
   for v, r in zip(vorgaenge, vrows):
      if v["kurve"]:
         kw = KA.kennwerte_datei(r["messdatei"])
         if kw and kw["n_last"]:
            v["umax_v"], v["umin_v"] = round(kw["umax"], 3), round(kw["umin"], 3)
   ges = None
   try:
      from . import gesundheit as GES
      e = GES.bewerten(nummer)
      ges = dict(stufe=e.get("stufe", 0), wort=tr(e.get("wort", "")), farbe=e.get("farbe", ""),
                 keine_daten=not e.get("vorgaenge"),
                 befunde=[dict(stufe=s, text=tr(t)) for s, t in e.get("befunde", [])],
                 empfehlung=[tr(t) for t in e.get("empfehlung", [])],
                 kapazitaeten=[dict(datum=d, ah=k) for d, k in e.get("kapazitaeten", [])][-20:],
                 ri=[dict(datum=d, mohm=round(rw * 1000.0, 0)) for d, _k, rw, _w in e.get("widerstaende", [])][-20:])
      # Mac-App 0.9.1: Hinweis „vorzeitig voll – Innenwiderstand hoch“ je Vorgang (ausführlich + kurz)
      # hint "full early – internal resistance high" per process (full + short)
      sp_ = T.sprache_pruefen(sprache)
      for v in vorgaenge:
         h = (e.get("hinweise") or {}).get(v["id"])
         if h is not None:
            v["hinweis"] = h.text(sp_) if hasattr(h, "text") else str(h)
            v["hinweis_kurz"] = T.t("befund.vorzeitig_voll_kurz", sp_)
   except Exception:
      _plog.warning("detail: Gesundheitsabschnitt fehlt in der Detailansicht", exc_info=True)
   aufgaben = []
   try:
      from . import erinnerung as ERI
      for f in ERI.aufgaben(nummer=nummer):
         aufgaben.append(dict(aufgabe=f.get("aufgabe"), name=tr(f.get("aufgabe_name") or ""),
                              faellig=f["faellig"].strftime("%Y-%m-%dT%H:%M") if f.get("faellig") else None,
                              art=f.get("art"), text=tr(f.get("text") or ""), grund=tr(f.get("grund") or "")))
   except Exception:
      _plog.warning("detail: Aufgaben fehlen in der Detailansicht", exc_info=True)
   g = lambda n: (a[n] if n in keys else None)       # noqa: E731
   from .alccore import dict_akku_spannung
   stamm = dict(nummer=nummer, bezeichnung=g("bezeichnung") or "", akkutyp=g("vname") or x.get("akkutyp", ""),
                akkutyp_id=g("vorlage_id"), hersteller=g("hersteller") or "", typbez=g("typbez") or "",
                bauform=g("bauform") or "", chemie=_chemie_name(g("akkutyp")), chemie_code=g("akkutyp"),
                zellen=g("zellen"), cnenn_ah=g("cnenn"), ilad_a=g("ilad"), ientl_a=g("ientl"),
                nennspannung_v=(round(dict_akku_spannung.get(g("akkutyp"), 0) * (g("zellen") or 0), 2)
                                if g("akkutyp") is not None and g("zellen") else None),
                kaufdatum=g("kaufdatum") or "", haendler=g("haendler") or "", preis=g("preis"),
                angelegt=g("datum") or "", herkunft=g("herkunft") or "", notiz=g("notiz") or "",
                einsatzort=g("einsatzort") or "", gast=bool(g("gast")), besitzer=g("besitzer") or "",
                ausgemustert=bool(g("ausgemustert")), ausgemustert_seit=g("ausgemustert_seit") or "",
                ausgemustert_grund=g("ausgemustert_grund") or "")
   # Mac-App 0.9.3: Merkmal Flachkopf (flachkopf, flachkopf_akku, flachkopf_typ) / flat-top attribute
   from . import flachkopf as FK
   stamm.update(FK.api_felder(a))
   # Mac-App 0.9.2: ergänzend Quellen-Link der Katalogvorlage und Archivkopie (quelle_url, quelle_archiv)
   # 0.9.2: additionally the catalogue template's source link and archived copy
   from . import archivlinks as ARL
   kq = ""
   try:
      if g("katalog_id"):
         from . import akkukatalog as K
         kq = (K.vorlage(g("katalog_id")) or {}).get("quelle") or ""
   except Exception:
      _plog.warning("detail: Quellenangabe", exc_info=True)
      kq = ""
   stamm.update(ARL.api_felder(kq, sprache))
   zustand = dict(kapazitaet_gemessen_ah=x.get("kapazitaet_gemessen_ah"), zustand_prozent=x.get("zustand_prozent"),
                  ri_mohm=x.get("ri_mohm"), zyklen=x.get("zyklen"), alter_jahre=x.get("alter_jahre"),
                  gesundheit=ges)
   # DE: Mac-App 0.9.3.1 (erster Windows-Test): „faellig“ (Aufgabe, Text) in der Sprache wie in der Akkuliste der API
   # EN: 0.9.3.1 (first Windows test): "faellig" (task, text) in the language, as in the API's battery list
   fae = x.get("faellig")
   if en and isinstance(fae, dict):
      fae = dict(fae, aufgabe=tr(fae.get("aufgabe")), text=tr(fae.get("text")))
   return dict(stamm=stamm, zustand=zustand, vorgaenge=vorgaenge, erinnerungen=aufgaben,
               faellig=fae, im_geraet=x.get("im_geraet"), einsatz=einsatz,
               einsatzgeraet=x.get("einsatzgeraet", ""), letzter_vorgang=vorgaenge[0]["id"] if vorgaenge else None)


def kurve(vorgang_id, punkte=300, mit_achse=False):
   """Kleine Kurve eines Vorgangs: [[s, V, A], …] ausgedünnt. / small curve of a process, thinned.
   Mac-App 0.9.1: mit_achse=True liefert (punkte, achse) – achse aus ALLEN Punkten ohne Leerlaufspitzen
   (kurvenachse.achse: u_min/u_max, umax/umin unter Last, i_min/i_max). / with the axis from all points."""
   from .akkudb import db
   with db() as c:
      r = c.execute("SELECT messdatei FROM vorgaenge WHERE id=?", (int(vorgang_id),)).fetchone()
   if not r or not r["messdatei"] or not os.path.exists(r["messdatei"]):
      return None
   from . import gesundheit as GES
   d = GES.amw_lesen(r["messdatei"])
   if not d:
      return None
   pkt = d.get("punkte") or []
   if not pkt:
      return ([], None) if mit_achse else []
   t0 = pkt[0][0]
   schritt = max(1, len(pkt) // max(10, int(punkte)))
   aus = []
   for i in range(0, len(pkt), schritt):
      p = pkt[i]
      vz = -1 if (len(p) > 3 and p[3] == "E") else 1
      aus.append([round(p[0] - t0, 1), round(p[1], 4), round(vz * p[2], 4)])
   if not mit_achse:
      return aus
   # Mac-App 0.9.1: Achse aus den vollen Punkten (nicht den ausgedünnten) / axis from the full points
   from . import kurvenachse as KA
   inenn = max(d.get("ilad") or 0, d.get("ientl") or 0) or None
   voll = [[p[0], p[1], (-1 if (len(p) > 3 and p[3] == "E") else 1) * p[2]] for p in pkt]
   return aus, KA.achse(voll, inenn)


# ----------------------------------------------------------------------------------------------- Ansicht je Benutzer
_LOCK = threading.RLock()


def _ansicht_pfad():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Ansichten.json")


def _ansicht_datei():
   """Gespeicherte Ansichten ohne Anmeldung lesen (leer bei Fehler). / reads the stored views without login."""
   try:
      with open(_ansicht_pfad(), encoding="utf-8") as f:
         d = json.load(f)
         return d if isinstance(d, dict) else {}
   except (OSError, ValueError):
      return {}


def ansicht_lesen(konto=None, benutzer="", ort="akkuliste"):
   """Letzte Sortierung/Filter eines Benutzers (Konto) bzw. des Maschinenzugangs. / last view of a user."""
   d = None
   if konto is not None and benutzer:
      try:
         d = (konto.einstellungen(benutzer) or {}).get(ort)
      except Exception:
         _plog.debug("ansicht_lesen: Benutzereinstellung nicht lesbar", exc_info=True)
         d = None
   if d is None:
      with _LOCK:
         d = _ansicht_datei().get((benutzer or "").lower() or "_token", {}).get(ort)
   return dict(STANDARD, **(d or {}))


def ansicht_setzen(konto=None, benutzer="", werte=None, ort="akkuliste"):
   """Sortierung und Filter merken – je Benutzer im Konto, sonst in der Ansichtsdatei; Werte werden bereinigt.
   EN: stores sorting and filters – per user in the account, else in the view file; the values are sanitised."""
   w = dict(werte or {})
   neu = dict(sort=w.get("sort") if w.get("sort") in SORTIERUNG else "nummer",
              richtung="ab" if str(w.get("richtung")) in ("ab", "desc") else "auf",
              filter={k: str(v)[:80] for k, v in (w.get("filter") or {}).items() if k in FILTER and str(v) != ""})
   if konto is not None and benutzer:
      try:
         konto.einstellungen_setzen(benutzer, {ort: neu})
         return neu
      except Exception:
         _plog.exception("ansicht_setzen: Rückfall auf die Ansichtsdatei")
   with _LOCK:
      d = _ansicht_datei()
      d.setdefault((benutzer or "").lower() or "_token", {})[ort] = neu
      p = _ansicht_pfad()
      os.makedirs(os.path.dirname(p), exist_ok=True)
      with open(p + ".neu", "w", encoding="utf-8") as f:
         json.dump(d, f, ensure_ascii=False, indent=1)
      os.replace(p + ".neu", p)
   return neu
