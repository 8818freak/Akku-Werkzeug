# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Gastakkus (Fremdakkus, z. B. von Freunden) – ohne Qt, für Programm, Dienst und Webseite
# Mac app 0.7.0: guest batteries (other people's batteries) – without Qt, for window, service and web page
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Gastakkus haben den Nummernkreis G-001, G-002 …, stehen nicht in den eigenen Statistiken, Fälligkeiten, Erinnerungen
# und Bestandslisten (Filter „Gastakkus zeigen“), können aber alles: Ladelotse, Erstaufnahme, Bericht ohne eigene Daten.
# „Übernehmen“ macht daraus einen eigenen Akku (Geschichte bleibt); „Entfernen“ legt ihn samt Geschichte in den
# Papierkorb, aus dem er sich wiederherstellen läßt.
# guest batteries: numbers G-001 …, excluded from own statistics/due lists/inventory, all functions available;
# "take over" makes it an own battery (history kept); "remove" moves it with its history to the recycle bin.
#
import datetime
import json
import re

from .alccore import *
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

PRAEFIX = "G-"
# Tabellen mit Akkunummer (Geschichte) / tables with a battery number (history)
# Mac-App 0.9.4: dazu Innenwiderstand von Hand und offene Handvorgänge / plus manual Ri and open manual runs
_GESCHICHTE = ("vorgaenge", "logbuch", "lsd_pruefung", "einsatz", "ri_messungen", "hand_offen")


def _db():
   from .akkudb import db
   return db()


def ist_gastnummer(nr):
   return bool(re.fullmatch(r"G-\d{3,}", (nr or "").strip(), re.I))


def ist_gast(nummer):
   """True, wenn der Akku als Gastakku markiert ist. / True if the battery is marked as a guest battery."""
   with _db() as c:
      r = c.execute("SELECT gast FROM akkus WHERE nummer=?", (nummer,)).fetchone()
   return bool(r and r[0])


def naechste_nummer():
   """Nächste freie Gastnummer G-001 … (auch Papierkorb-Nummern bleiben belegt). / next free guest number."""
   with _db() as c:
      belegt = {n for (n,) in c.execute("SELECT nummer FROM akkus")} | \
               {n for (n,) in c.execute("SELECT nummer FROM papierkorb")}
   i = 1
   while "%s%03d" % (PRAEFIX, i) in belegt:
      i += 1
   return "%s%03d" % (PRAEFIX, i)


def anlegen(vorlage_id=None, akkutyp=None, zellen=None, cnenn=None, besitzer="", notiz="", bezeichnung=""):
   """Gastakku schnell anlegen: aus einer Vorlage (Akkutyp) oder aus Typ/Zellen/Kapazität (dann wird ein Akkutyp
   „Gast: …“ angelegt bzw. wiederverwendet). Liefert die neue Nummer.
   quickly create a guest battery from a template or from type/cells/capacity. Returns the new number."""
   from . import empfehlung as EMP
   with _db() as c:
      if vorlage_id is None:
         if akkutyp is None or not zellen or not cnenn:
            raise ValueError(T.KText("c_gast.angaben_fehlen"))
         akkutyp, zellen, cnenn = int(akkutyp), int(zellen), float(cnenn)
         if akkutyp not in dict_akku_typ or not 1 <= zellen <= 40 or not 0.01 <= cnenn <= 500:
            raise ValueError(T.KText("c_gast.angaben_ungueltig"))
         name = T.KText("c_gast.vorlagenname") % (dict_akku_typ[akkutyp], zellen, ("%g" % cnenn).replace(".", ","))
         r = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()
         if r:
            vorlage_id = r[0]
         else:
            # Ströme vorsichtig: 0,1 C laden/entladen als „feste Werte“; der Lotse nutzt ohnehin das Profil
            # cautious currents: 0.1 C as fixed values; the pilot uses the profile anyway
            fam = EMP.familie(dict(akkutyp=akkutyp, chemie=""))
            cur = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,notiz,profil) VALUES(?,?,?,?,?,?,?,?)",
                            (name, akkutyp, zellen, cnenn, round(cnenn * 0.1, 3), round(cnenn * 0.1, 3),
                             "für Gastakkus angelegt", "schonend" if fam in ("li", "blei") else "normal"))
            vorlage_id = cur.lastrowid
      elif c.execute("SELECT 1 FROM vorlagen WHERE id=?", (int(vorlage_id),)).fetchone() is None:
         raise ValueError(T.KText("c_gast.vorlage_unbekannt"))
   nr = naechste_nummer()
   heute = datetime.date.today().isoformat()
   with _db() as c:
      c.execute("""INSERT INTO akkus(nummer,bezeichnung,vorlage_id,herkunft,notiz,datum,gast,besitzer,gast_seit,erinnerung)
                   VALUES(?,?,?,?,?,?,1,?,?,'aus')""",
                (nr, bezeichnung or "", int(vorlage_id), "Gast", notiz or "", heute, besitzer or "", heute))
   from .akkudb import ereignis
   ereignis(nr, None, "info",
            T.KText("c_gast.angelegt_besitzer") % besitzer if besitzer else T.KText("c_gast.angelegt"))
   return nr


def liste():
   """[dict(nummer, besitzer, vname, gast_seit, letzte_nutzung)] aller Gastakkus, nach Nummer sortiert.
   all guest batteries with owner and last use, sorted by number."""
   with _db() as c:
      rows = c.execute("""SELECT a.nummer, a.besitzer, a.gast_seit, a.notiz, v.name AS vname,
                          (SELECT MAX(zeit) FROM logbuch l WHERE l.nummer=a.nummer) AS zuletzt
                          FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id WHERE COALESCE(a.gast,0)=1
                          ORDER BY a.nummer""").fetchall()
   return [dict(nummer=r["nummer"], besitzer=r["besitzer"] or "", vname=r["vname"] or "", gast_seit=r["gast_seit"] or "",
                notiz=r["notiz"] or "", zuletzt=(r["zuletzt"] or "")[:10]) for r in rows]


def nachfrage_faellig(tage=None):
   """Gastakkus, die seit „tage“ Tagen nicht benutzt wurden (Nachfrage „noch behalten?“). Einstellung
   gast_nachfrage_tage (0 = aus, ab Werk 30). / guest batteries unused for "tage" days."""
   if tage is None:
      try:
         from .alcconfig import ALCCONFIG
         tage = int(ALCCONFIG.get("pyalc7t", "gast_nachfrage_tage", 30) or 0)
      except Exception:
         tage = 30
   if not tage:
      return []
   grenze = (datetime.date.today() - datetime.timedelta(days=int(tage))).isoformat()
   return [g for g in liste() if (g["zuletzt"] or g["gast_seit"] or "9999") < grenze]


def uebernehmen(nummer, neue_nummer=None):
   """Gastakku in den eigenen Bestand übernehmen: neue (eigene) Nummer, Geschichte wandert mit.
   take a guest battery into own stock: new number, history moves along."""
   from .akkudb import naechste_freie, nummer_belegt, ereignis
   if not ist_gast(nummer):
      raise ValueError(T.KText("c_gast.kein_gastakku") % nummer)
   neu = (neue_nummer or "").strip() or naechste_freie()
   if neu != nummer and nummer_belegt(neu):
      raise ValueError(T.KText("c_gast.nummer_vergeben") % neu)
   with _db() as c:
      c.execute("UPDATE akkus SET nummer=?, gast=0, herkunft=CASE WHEN herkunft='Gast' THEN 'vom Gast übernommen' "
                "ELSE herkunft END, erinnerung='auto' WHERE nummer=?", (neu, nummer))
      for t in _GESCHICHTE:
         c.execute("UPDATE %s SET nummer=? WHERE nummer=?" % t, (neu, nummer))
   ereignis(neu, None, "info", T.KText("vm093f.lb_gast_uebernommen") % (nummer, neu))
   return neu


def entfernen(nummer):
   """Gastakku samt Geschichte in den Papierkorb legen. / move a guest battery with its history to the bin."""
   if not ist_gast(nummer):
      raise ValueError(T.KText("c_gast.kein_gastakku") % nummer)
   with _db() as c:
      daten = {"akkus": [dict(r) for r in c.execute("SELECT * FROM akkus WHERE nummer=?", (nummer,))]}
      for t in _GESCHICHTE:
         daten[t] = [dict(r) for r in c.execute("SELECT * FROM %s WHERE nummer=?" % t, (nummer,))]
      c.execute("INSERT INTO papierkorb(nummer,zeit,daten) VALUES(?,?,?)",
                (nummer, datetime.datetime.now().replace(microsecond=0).isoformat(), json.dumps(daten, ensure_ascii=False)))
      for t in ("akkus",) + _GESCHICHTE:
         c.execute("DELETE FROM %s WHERE nummer=?" % t, (nummer,))
   return True


def papierkorb():
   """Liste der Einträge im Papierkorb, neueste zuerst. / list of the entries in the bin, newest first."""
   with _db() as c:
      return [dict(id=r["id"], nummer=r["nummer"], zeit=r["zeit"]) for r in
              c.execute("SELECT id, nummer, zeit FROM papierkorb ORDER BY id DESC")]


def wiederherstellen(eintrag_id):
   """Eintrag aus dem Papierkorb zurückholen. Liefert die Nummer. / restore an entry from the bin."""
   with _db() as c:
      r = c.execute("SELECT nummer, daten FROM papierkorb WHERE id=?", (int(eintrag_id),)).fetchone()
      if r is None:
         raise ValueError(T.KText("c_gast.nicht_im_papierkorb"))
      if c.execute("SELECT 1 FROM akkus WHERE nummer=?", (r["nummer"],)).fetchone():
         raise ValueError(T.KText("c_gast.nummer_wieder_vergeben") % r["nummer"])
      daten = json.loads(r["daten"])
      for t in ("akkus",) + _GESCHICHTE:
         spalten = {x[1] for x in c.execute("PRAGMA table_info(%s)" % t)}
         for zeile in daten.get(t, []):
            z = {k: v for k, v in zeile.items() if k in spalten and not (k == "id" and t != "akkus")}
            c.execute("INSERT INTO %s(%s) VALUES(%s)" % (t, ",".join(z), ",".join("?" * len(z))), list(z.values()))
      c.execute("DELETE FROM papierkorb WHERE id=?", (int(eintrag_id),))
   return r["nummer"]


def papierkorb_leeren(eintrag_id=None):
   """Leert den Papierkorb ganz oder nur einen Eintrag. / empties the whole bin or only one entry."""
   with _db() as c:
      if eintrag_id is None:
         c.execute("DELETE FROM papierkorb")
      else:
         c.execute("DELETE FROM papierkorb WHERE id=?", (int(eintrag_id),))


def gaeste_zeigen():
   """Einstellung „Gastakkus zeigen“ für Bestandslisten (ab Werk aus). / setting "show guest batteries"."""
   try:
      from .alcconfig import ALCCONFIG
      return bool(ALCCONFIG.get("pyalc7t", "gaeste_zeigen", False))
   except Exception:
      return False


# SQL-Bedingung für eigene Akkus (Statistiken, Fälligkeiten) / SQL condition for own batteries
NUR_EIGENE = T.kennung("COALESCE(a.gast,0)=0")
