# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Herstellerangabe gegen Messung – Sollwerte aus der Katalogvorlage des Akkutyps neben den eigenen Meßwerten,
# Abweichung in %; Hinweis auf mögliche Fälschung/Altware bei neuen Zellen deutlich unter der Mindestkapazität.
# Manufacturer data vs. measurement – target values from the catalogue template next to own measurements,
# deviation in %; note on possible fake/old stock for new cells clearly below the rated capacity.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log

from . import texte as T

FAELSCHUNG_PROZENT = 85    # neue Zelle (höchstens 3 Zyklen) unter 85 % der Mindestkapazität / new cell below 85 %
FAELSCHUNG_ZYKLEN = 3


def _z(x, n=0):
   return ("%.*f" % (n, x)).replace(".", ",")


def vergleich(nummer):
   """dict(vorlage, zeilen=[dict(titel, soll, ist, abw, farbe, hinweis)], hinweise=[]) oder None, wenn der Akkutyp
   nicht aus dem Katalog stammt. / comparison or None if the battery type is not from the catalogue."""
   from .akkudb import akku, db, gemessene_kapazitaet
   from . import akkukatalog as K
   a = akku(nummer)
   if a is None or not a["katalog_id"]:
      return None
   v = K.vorlage(a["katalog_id"])
   if v is None:
      return dict(vorlage=None, zeilen=[], hinweise=[T.t("c_sollist.vorlage_fehlt", "de") % a["katalog_id"]])
   zeilen, hinweise = [], []
   with db() as c:
      zyklen = c.execute("""SELECT COUNT(*) FROM vorgaenge WHERE nummer=? AND entladen >= 0.05
                            AND COALESCE(ergebnis,'') NOT LIKE 'Abbruch%'""", (nummer,)).fetchone()[0]
   # Kapazität (gegen Mindestkapazität, sonst typische) / capacity (against rated, else typical)
   kap, am = gemessene_kapazitaet(nummer)
   soll = v.get("c_min_mah") or v.get("c_typ_mah")
   if soll:
      soll_t = " / ".join(x for x in (("min. %s mAh" % _z(v["c_min_mah"])) if v.get("c_min_mah") else "",
                                       ("typ. %s mAh" % _z(v["c_typ_mah"])) if v.get("c_typ_mah") else "") if x)
      if kap:
         ist = kap * 1000.0
         abw = 100.0 * (ist - soll) / soll
         farbe = "#2a8a3a" if abw >= -5 else ("#c60" if abw >= -20 else "#d22")
         zeilen.append(dict(titel=T.t("c_sollist.kapazitaet", "de"), soll=soll_t, ist="%s mAh (%s)" % (_z(ist), (am or "")[:10]), abw=abw,
                            farbe=farbe, hinweis=T.t("c_sollist.gegen_min", "de") if v.get("c_min_mah") else T.t("c_sollist.gegen_typ", "de")))
         if zyklen <= FAELSCHUNG_ZYKLEN and ist < FAELSCHUNG_PROZENT / 100.0 * soll:
            hinweise.append(T.t("c_sollist.faelschung", "de") % round(100 * ist / soll))
      else:
         zeilen.append(dict(titel=T.t("c_sollist.kapazitaet", "de"), soll=soll_t, ist=T.t("c_sollist.nicht_gemessen", "de"), abw=None, farbe="gray", hinweis=""))
   # Innenwiderstand: Katalogwert gilt für das ganze Teil (zellen Zellen) / catalogue value is for the whole item
   if v.get("ri_mohm"):
      ri = None
      try:
         from . import gesundheit as GES
         e = GES.kurzbewertung(nummer)[3]
         if e and e.get("r_zelle"):
            ri = e["r_zelle"] * 1000.0 * int(v.get("zellen") or 1)
      except Exception:
         _plog.debug("vergleich: Innenwiderstand im Soll/Ist", exc_info=True)
      if ri:
         abw = 100.0 * (ri - v["ri_mohm"]) / v["ri_mohm"]
         zeilen.append(dict(titel=T.t("c_sollist.innenwiderstand", "de"), soll="%s mΩ" % _z(v["ri_mohm"], 1), ist=T.t("c_sollist.ri_schaetzung", "de") % _z(ri, 1),
                            abw=abw, farbe="#2a8a3a" if abw <= 50 else ("#c60" if abw <= 150 else "#d22"),
                            hinweis=T.t("c_sollist.ri_hinweis", "de")))
      else:
         zeilen.append(dict(titel=T.t("c_sollist.innenwiderstand", "de"), soll="%s mΩ" % _z(v["ri_mohm"], 1), ist=T.t("c_sollist.nicht_geschaetzt", "de"),
                            abw=None, farbe="gray", hinweis=""))
   if v.get("zyklen"):
      anteil = 100.0 * zyklen / v["zyklen"]
      zeilen.append(dict(titel=T.t("c_sollist.zyklen", "de"), soll="%d%s" % (v["zyklen"], (" (%s)" % v["zyklen_bedingung"]) if v.get("zyklen_bedingung") else ""),
                         ist="%d" % zyklen, abw=None, farbe="#2a8a3a" if anteil < 80 else "#c60",
                         hinweis=T.t("c_sollist.zyklen_verbraucht", "de") % round(anteil)))
   if v.get("selbstentladung"):
      ist = "–"
      try:
         from . import lsd
         r = lsd.letzte(nummer)
         if r is not None and r["phase"] == "fertig" and r["tage"]:
            pm = r["pro_monat"] if "pro_monat" in r.keys() and r["pro_monat"] is not None else \
               (100.0 - (r["prozent"] or 0)) / r["tage"] * 30.44
            ist = T.t("c_sollist.je_monat", "de") % (_z(pm, 1), round(r["prozent"] or 0), round(r["tage"]))
      except Exception:
         _plog.debug("vergleich: Selbstentladung im Soll/Ist", exc_info=True)
      zeilen.append(dict(titel=T.t("c_sollist.selbstentladung", "de"), soll=v["selbstentladung"], ist=ist, abw=None, farbe="#222", hinweis=""))
   if v.get("u_entladeschluss_v"):
      zeilen.append(dict(titel=T.t("c_sollist.entladeschluss", "de"), soll="%s V" % _z(v["u_entladeschluss_v"], 2), ist=T.t("c_sollist.geraeteeinstellung", "de"),
                         abw=None, farbe="gray", hinweis=""))
   return dict(vorlage=v, zeilen=zeilen, hinweise=hinweise)


def html(nummer, sprache=None):
   """Baustein für die Akku-Seite und den Lebenslauf. sprache (Mac-App 0.9.1): Vorgabe Programmsprache; die
   deutschen Texte aus vergleich() laufen über die Übersetzungstabelle.
   part for the battery page and life cycle. sprache: default program language; the German texts from vergleich()
   go through the translation table."""
   sp = T.sprache_pruefen(sprache) if sprache else T.sprache()
   u = (lambda x: x) if sp == "de" else (lambda x: T.uebersetzen(x, sp) if x else x)
   e = vergleich(nummer)
   if e is None:
      return ""
   z = ["<p style='margin:10px 0 2px 0'><b>%s</b>" % T.t("c_sollist.titel", sp)]
   if e["vorlage"] is not None:
      q = e["vorlage"].get("quelle", "")
      # Mac-App 0.9.2: dazu die Archivkopie (archive.org) / 0.9.2: plus the archived copy
      from . import archivlinks as ARL
      z.append(" <span style='color:gray'>(%s%s)</span>" % (e["vorlage"].get("bezeichnung", e["vorlage"]["id"]),
               (", <a href='%s'>%s</a>%s" % (q, T.t("c_sollist.datenblatt", sp), ARL.html_zusatz(q, sp, ", ")))
               if q.startswith("http") else ""))
   z.append("</p><table cellspacing=0 cellpadding=2><tr style='color:gray'><td></td><td>%s</td><td>%s</td>"
            "<td>%s</td></tr>" % (T.t("c_sollist.hersteller", sp), T.t("c_sollist.gemessen", sp), T.t("c_sollist.abweichung", sp)))
   for r in e["zeilen"]:
      z.append("<tr><td style='color:gray'>%s</td><td>%s</td><td>%s</td><td style='color:%s'>%s</td></tr>" % (
         u(r["titel"]), u(r["soll"]), u(r["ist"]), r["farbe"], ("%+d %%" % round(r["abw"])) if r["abw"] is not None else
         ("<span style='color:gray'>%s</span>" % u(r["hinweis"]) if r["hinweis"] else "")))
      if r["abw"] is not None and r["hinweis"]:
         z.append("<tr><td></td><td colspan=3 style='color:gray;font-size:small'>%s</td></tr>" % u(r["hinweis"]))
   z.append("</table>")
   if e["vorlage"] is not None:
      # Mac-App 3.5.1: lokales Datenblatt aus dem Archiv (nur mit Basisordner) / local data sheet from the archive
      try:
         from . import akkukatalog as K
         z += K.datenblatt_html(e["vorlage"])
      except Exception:
         _plog.debug("html: Datenblattabschnitt", exc_info=True)
   for h in e["hinweise"]:
      z.append("<p style='color:#d22;margin:2px 0'>%s</p>" % u(h))
   return "".join(z)
