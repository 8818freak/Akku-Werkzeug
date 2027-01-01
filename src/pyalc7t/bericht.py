# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# PDF-Bericht je Akku oder Satz – z. B. als Beilage beim Verkauf eines Geräts.
# Mac app extension to pyalc7t (GPLv2 or later):
# PDF report per battery or set – e.g. as enclosure when selling a device.
#
# Aufbau: QTextDocument (HTML mit eingebetteten Diagrammen aus verlauf.bild/temperaturbild) wird seitenweise
# per QPainter auf einen QPdfWriter gezeichnet; die Fußzeile (Datum, „ALC 7000 <Version>“, Seite x von y)
# zeichnet erzeugen() selbst.
# Structure: a QTextDocument (HTML with embedded charts from verlauf.bild/temperaturbild) is painted page by
# page onto a QPdfWriter via QPainter; erzeugen() draws the footer itself.
#
# Neue Spalten/Tabellen (kaufdatum, haendler, preis, einsatzort, energie_wh, temp_max, einsatz…) und die Module
# lebenslauf/einsatz werden nur genutzt, wenn vorhanden.
# New columns/tables and the modules lebenslauf/einsatz are only used if present.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import sqlite3
import datetime
import html as _html
import os

from PySide6 import QtCore, QtGui, QtWidgets
from .alccore import APP_NAME, MAC_VERSION

from . import gesundheit as GES
from . import verlauf as VER

RAND_MM = 15.0
FUSS_MM = 10.0
BILD_BREITE = 640          # logische Punkte (96 dpi) / logical points (96 dpi)

# Mac-App 0.9.1: Sprache des Berichts (Programmsprache bzw. bei API-Aufruf die Sprache des Aufrufers). Gesetzt von
# bericht_html() für die Dauer eines Berichts; die deutschen Vorlagen bleiben im Code, _u() übersetzt sie über die
# Übersetzungstabelle (texte/en/uebersetzung_*.toml). Deutsch bleibt Wort für Wort wie bisher.
# Mac app 0.9.1: language of the report (program language or, for API calls, the caller's language). Set by
# bericht_html() for the duration of one report; German templates stay in the code, _u() translates them via the
# translation table. German stays word for word as before.
_SP = ["de"]


def _sprache(sprache=None):
   from . import texte as T
   return T.sprache_pruefen(sprache) if sprache else T.sprache()


def _pn094(name):
   """Mac-App 0.9.4: gespeicherten Programmnamen herstellerneutral (deutsch; _u übersetzt). / neutral program name."""
   from . import programmnamen as _PN094
   return _PN094.gespeichert_anzeige(name or "", "de")


def _u(x):
   """Mac-App 0.9.1: Text in die Berichtssprache (Bausteine, Vorlagen, gespeicherte deutsche Werte).
   text into the report language (building blocks, templates, stored German values)."""
   from . import texte as T
   if x is None or x == "":
      return x
   return T.uebersetzen(x, _SP[0])


def _t(schluessel, **werte):
   """Mac-App 0.9.1: Katalogtext (texte/*/nachtrag091_englisch.toml) in der Berichtssprache. / catalogue text."""
   from . import texte as T
   return T.t(schluessel, _SP[0], **werte)


def _g(x):
   """Mac-App 0.9.1: Überschrift/Spaltenkopf in der Berichtssprache mit großem Anfangsbuchstaben (manche Katalog-
   begriffe sind im Englischen klein). / heading in the report language, capitalised (some terms are lower case)."""
   x = _u(x)
   return x[:1].upper() + x[1:] if x else x


def _e(x):
   return _html.escape(str(x if x is not None else ""))


def _zahl(x, st=3):
   # Mac-App 0.9.1: Dezimalzeichen der Berichtssprache / decimal sign of the report language
   if _SP[0] == "de":
      return GES.zahl(x, st)
   from . import texte as T
   return T.Zahl(x, st).text(_SP[0])


def _spalten(c, tabelle):
   """Spaltennamen einer Tabelle (leer, wenn es sie nicht gibt) – für ältere Datenbanken.
   column names of a table (empty if it does not exist) – for older databases."""
   try:
      return {r[1] for r in c.execute("PRAGMA table_info(%s)" % tabelle)}
   except sqlite3.Error:
      _plog.debug("_spalten", exc_info=True)
      return set()


def _datumsformat():
   """Mac-App 0.9.1: Datumsformat der Berichtssprache (sprache.toml). / date format of the report language."""
   if _SP[0] == "de":
      return "%d.%m.%Y"
   from . import texte as T
   return T._sprachwert(_SP[0], "datum", "%Y-%m-%d")


def _tag(s):
   """Datum/Zeit aus der Datenbank im Datumsformat des Berichts; sonst unverändert.
   date/time from the database in the report's date format; else returned unchanged."""
   for f in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
      try:
         return datetime.datetime.strptime((s or "")[:16], f).strftime(_datumsformat() + (" %H:%M" if "H" in f else ""))
      except ValueError:
         pass
   return s or ""


def _text(v):
   """Rückgabe fremder Funktionen (str, dict, Liste, Tupel) als Text / foreign return values as text."""
   if v is None:
      return ""
   if isinstance(v, str):
      return v
   if isinstance(v, dict):
      for k in ("text", "vorschlag", "empfehlung", "html"):
         if v.get(k):
            return str(v[k])
      return ""
   if isinstance(v, (list, tuple)):
      return " ".join(_text(x) for x in v if x)
   return str(v)


def _einsatzgeraet(c, nummer):
   """Aktuelles Einsatzgerät (Name, Typ, Standort) oder "" / current device of use or ""."""
   try:
      r = c.execute("""SELECT g.name, g.typ, g.standort, e.von FROM einsatz e JOIN einsatzgeraete g ON g.id=e.geraet_id
                       WHERE e.nummer=? AND COALESCE(e.bis,'')='' ORDER BY e.id DESC LIMIT 1""", (nummer,)).fetchone()
   except (sqlite3.Error, OSError):
      _plog.debug("_einsatzgeraet", exc_info=True)
      return ""
   if not r:
      return ""
   t = r["name"] or ""
   zus = ", ".join(x for x in (_u(r["typ"]), r["standort"]) if x)
   if zus:
      t += " (%s)" % zus
   if r["von"]:
      t += _t("nachtrag091.seit", datum=_tag(r["von"]))
   return t


# --------------------------------------------------------------------------- HTML
# Mac-App 0.7.0: Bericht für den Besitzer eines Gastakkus – ohne eigene Daten (Kauf, Händler, Preis, Einsatz,
# Herkunft, Notiz, Lebenslauf) / report for a guest battery's owner – without own data
_GAST = [False]


def _stammdaten(a, c, nummer):
   """HTML-Tabelle mit den Stammdaten des Akkus (für Gastakkus nur die Grunddaten, ohne eigene Kaufdaten).
   HTML table with the battery's master data (for guest batteries only the basics, no purchase data)."""
   if _GAST[0]:
      felder = [(T.KText("liste.nummer"), nummer), (T.KText("detail.besitzer"), a["besitzer"] if "besitzer" in a.keys() else ""),
                (T.KText("c_bericht.akkutyp"), a["vname"]), (T.KText("c_bericht.bauform"),
                                                             _u(a["bauform"])), (T.KText("c_bericht.chemie"), _u(a["chemie"]))]
      if a["zellen"]:
         felder.append((T.KText("c_bericht.zellen_nennkapazitaet"), _u(T.KText("c_bericht.zelle_n_ah")) % (a["zellen"],
                                                                                                           _zahl(a["cnenn"] or 0))))
      z = ["<table cellspacing=0 cellpadding=3 width='100%' style='border-collapse:collapse'>"]
      for k, v in felder:
         if v:
            z.append("<tr><td width='32%%' style='color:#555'>%s</td><td>%s</td></tr>" % (_e(_g(k)), _e(v)))
      z.append("</table>")
      return "".join(z)
   felder = [(T.KText("liste.nummer"), nummer), (T.KText("c_bericht.bezeichnung"), a["bezeichnung"]),
             (T.KText("c_bericht.akkutyp"), a["vname"]), (T.KText("c_bericht.hersteller_typ"),
                                                          " ".join(x for x in (a["hersteller"], a["typbez"]) if x)),
             (T.KText("c_bericht.bauform"), _u(a["bauform"])), (T.KText("c_bericht.chemie"), _u(a["chemie"]))]
   if a["zellen"]:
      felder.append((T.KText("c_bericht.zellen_nennkapazitaet"), _u(T.KText("c_bericht.zelle_n_ah")) % (a["zellen"],
                                                                                                        _zahl(a["cnenn"] or 0))))
   if a["ilad"] or a["ientl"]:
      felder.append((T.KText("c_bericht.lade_entladestrom"), "%s A / %s A" % (_zahl(a["ilad"] or 0),
                                                                              _zahl(a["ientl"] or 0))))
   sp = set(a.keys())
   felder.append((T.KText("c_bericht.erfasst_gebrauch_seit"), _tag(a["datum"])))
   for name, titel in (("kaufdatum", T.KText("detail.kaufdatum")), ("haendler", T.KText("detail.haendler")),
                       ("einsatzort", T.KText("c_bericht.einsatzort"))):
      if name in sp and a[name]:
         felder.append((titel, _tag(a[name]) if name == "kaufdatum" else a[name]))
   if "preis" in sp and a["preis"]:
      felder.append((T.KText("w_akku.preis"), "%s €" % _zahl(a["preis"], 2)))
   g = _einsatzgeraet(c, nummer)
   if g:
      felder.append((T.KText("c_bericht.einsatzgeraet"), g))
   felder.append((T.KText("detail.herkunft"), _u(a["herkunft"])))
   if a["ausgemustert"]:
      felder.append((T.KText("c_bericht.status"), _u("ausgemustert") + "%s%s" % (
         _t("nachtrag091.seit", datum=_tag(a["ausgemustert_seit"])) if a["ausgemustert_seit"] else "",
         (" – " + _u(a["ausgemustert_grund"])) if a["ausgemustert_grund"] else "")))
   else:
      felder.append((T.KText("c_bericht.status"), _u(T.KText("c_bericht.gebrauch"))))
   felder.append((T.KText("detail.notiz"), a["notiz"]))
   z = ["<table cellspacing=0 cellpadding=3 width='100%' style='border-collapse:collapse'>"]
   for k, v in felder:
      if v:
         z.append("<tr><td width='32%%' style='color:#555'>%s</td><td>%s</td></tr>" % (_e(_g(k)), _e(v)))
   z.append("</table>")
   return "".join(z)


def _bewertung(nummer, e, lebenslauf_html=""):
   """HTML für den Gesamteindruck und die Befunde aus gesundheit.bewerten().
   HTML for the overall rating and the findings from gesundheit.bewerten()."""
   zeichen = {0: "✓", 1: "•", 2: "▲", 3: "✖"}
   farben = {0: "#2a4", 1: "#666", 2: "#c90", 3: "#d22"}
   z = ["<p style='margin:4px 0'>%s <b style='color:%s'>%s</b></p>" % (_e(_u(T.KText("c_bericht.gesamteindruck"))), e.get("farbe", "gray"),
                                                                      _e(_u(e.get("wort", ""))))]
   if e.get("befunde"):
      z.append("<table cellspacing=0 cellpadding=2>")
      for s, t in sorted(e["befunde"], key=lambda x: -x[0]):
         z.append("<tr><td valign=top style='color:%s'><b>%s</b></td><td>%s</td></tr>" % (farben.get(s, "#666"), zeichen.get(s, "•"), _e(_u(t))))
      z.append("</table>")
   w = VER.warnung(nummer, sprache=_SP[0])
   if w:
      z.append("<p style='color:#d22;margin:4px 0'>▲ %s</p>" % _e(w))
   try:
      from . import lebenslauf
      v = lebenslauf.vorschlag(nummer)
      v = _u(v) if isinstance(v, str) else _text(v)      # Mac-App 0.9.1: Baustein in Berichtssprache / block
      if v and _e(v)[:60] not in lebenslauf_html and v[:60] not in lebenslauf_html:
         z.append("<p style='margin:4px 0'><b>%s</b> %s</p>" % (_e(_u(T.KText("c_bericht.einschaetzung"))), _e(v)))
   except (ImportError, AttributeError):
      pass
   except Exception:
      _plog.warning("_bewertung: Einschätzung fehlt im Bericht", exc_info=True)
   if e.get("empfehlung"):
      z.append("<p style='margin:4px 0 0 0'><b>%s</b></p><ol style='margin-top:0'>" % _e(_u(T.KText("befund.html_empfehlung"))))
      z += ["<li>%s</li>" % _e(_u(t)) for t in e["empfehlung"]]
      z.append("</ol>")
   return "".join(z)


def _messungen(c, nummer, a, anzahl=10):
   """Tabelle der letzten Vorgänge (Spalten nur, wenn Werte vorhanden sind); liefert (html, zeilen).
   table of the latest operations (columns only if values exist); returns (html, rows)."""
   sp = _spalten(c, "vorgaenge")
   rows = c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id DESC LIMIT ?", (nummer, anzahl)).fetchall()
   if not rows:
      return "<p style='color:gray'>%s</p>" % _e(_u(T.KText("c_bericht.keine_vorgaenge_aufgezeichnet"))), rows
   mit_e = "energie_wh" in sp and any(r["energie_wh"] for r in rows)
   mit_ee = "energie_entl_wh" in sp and any(r["energie_entl_wh"] for r in rows)
   mit_t = "temp_max" in sp and any(r["temp_max"] is not None for r in rows)
   kopf = [T.KText("detail.v_ende"), T.KText("c_bericht.kanal"), T.KText("detail.v_programm"),
           T.KText("detail.v_geladen"), T.KText("c_bericht.entladen")]
   if mit_e:
      kopf.append(T.KText("c_bericht.energie_geladen"))
   if mit_ee:
      kopf.append(T.KText("c_bericht.energie_entladen"))
   if mit_t:
      kopf.append(T.KText("w_ausw.temp_max"))
   kopf.append(T.KText("detail.v_ergebnis"))
   z = ["<table cellspacing=0 cellpadding=3 width='100%' border=1 style='border-collapse:collapse;border-color:#bbb'>",
        "<tr style='background:#eee'>" + "".join("<th align=left>%s</th>" % _e(_g(k)) for k in kopf) + "</tr>"]
   cnenn = a["cnenn"] or 0
   for r in rows:
      kanal = "" if r["kanal"] is None else str(r["kanal"])
      if "geraet" in sp and (r["geraet"] or 1) > 1:
         kanal = "G%d/%s" % (r["geraet"], kanal)
      ent = ""
      if r["entladen"]:
         ent = "%s Ah" % _zahl(r["entladen"])
         if cnenn:
            ent += " (%d %%)" % round(100 * r["entladen"] / cnenn)
      w = [_tag(r["ende"]), kanal, _u(_pn094(r["programm"])), ("%s Ah" % _zahl(r["geladen"])) if r["geladen"] else "", ent]
      if mit_e:
         w.append(("%s Wh" % _zahl(r["energie_wh"], 2)) if r["energie_wh"] else "")
      if mit_ee:
         w.append(("%s Wh" % _zahl(r["energie_entl_wh"], 2)) if r["energie_entl_wh"] else "")
      if mit_t:
         w.append(("%s °C" % _zahl(r["temp_max"], 1)) if r["temp_max"] is not None else "")
      erg = (r["ergebnis"] or "").replace(T.kennung(" (nachträglich zugeordnet)"), T.kennung(" (nachgetragen)"))
      # Mac-App 0.9.1: Zusatz „(nachgetragen)“ getrennt übersetzen / translate the suffix separately
      zusatz = T.KText("c_bericht.nachgetragen") if erg.endswith(" (nachgetragen)") else ""
      w.append(_u(erg[:len(erg) - len(zusatz)]) + (_u(zusatz) if zusatz else ""))
      z.append("<tr>" + "".join("<td>%s</td>" % _e(x) for x in w) + "</tr>")
   z.append("</table>")
   return "".join(z), rows


def _akku_html(nummer, bilder, erster):
   """HTML-Abschnitt für einen Akku; Diagramme landen in bilder, ab dem zweiten Akku mit Seitenumbruch.
   HTML section for one battery; charts go into bilder, page break from the second battery on."""
   from .akkudb import db, akku
   a = akku(nummer)
   umbruch = "" if erster else T.kennung(" style='page-break-before:always'")
   if a is None:
      return "<h2%s>%s</h2><p>%s</p>" % (umbruch, _e(_t("nachtrag091.akku_nr", nr=nummer)),
                                         _e(_u(T.KText("c_bericht.erfasst_2"))))
   e = GES.bewerten(nummer)
   d = VER.daten(nummer, bewertung=e)
   lh = ""
   try:
      if _GAST[0]:
         raise ImportError(T.KText("c_bericht.gast_ohne_lebenslauf"))
      from . import lebenslauf
      lh = lebenslauf.html(nummer, sprache=_SP[0]) or ""
   except (ImportError, AttributeError):
      pass
   except Exception:
      _plog.exception("_akku_html: Lebenslauf fehlt still im Bericht")
      lh = ""
   z = ["<h2%s>%s%s</h2>" % (umbruch, _e(_t("nachtrag091.akku_nr", nr=nummer)), (" – " + _e(a["bezeichnung"])) if a["bezeichnung"] else "")]
   with db() as c:
      z.append("<h3>%s</h3>" % _e(_g(T.KText("detail.stammdaten"))))
      z.append(_stammdaten(a, c, nummer))
      z.append("<h3>%s</h3>" % _e(_g(T.KText("c_bericht.zustand"))))
      z.append(_bewertung(nummer, e, lh))
      z.append("<h3>%s</h3>" % _e(_g(T.KText("c_bericht.verlauf"))))
      z.append(VER.html(nummer, d=d, ueberschrift=False, mit_warnung=False, sprache=_SP[0]))
      if d and (d["kap"] or d["ri"]):
         schl = "verlauf_%d" % len(bilder)
         bilder[schl] = VER.bild(nummer, BILD_BREITE, 300, 2.5, d=d, sprache=_SP[0])
         z.append("<p><img src='bild://%s' width='%d' height='300'></p>" % (schl, BILD_BREITE))
      # Mac-App 3.3: Herstellerangabe gegen Messung (nur Akkutypen aus dem Katalog)
      try:
         from . import sollist
         si = sollist.html(nummer, sprache=_SP[0])
         if si:
            z.append(si)
      except Exception:
         _plog.exception("_akku_html: Soll/Ist-Abschnitt fehlt still im Bericht")
      if lh:
         # lebenslauf.html bringt eine eigene Überschrift mit / brings its own heading
         if _u(T.KText("c_bericht.lebenslauf")) not in lh[:300]:
            z.append("<h3>%s</h3>" % _e(_g(T.KText("c_bericht.lebenslauf"))))
         z.append(lh)
      tab, rows = _messungen(c, nummer, a)
      z.append("<h3>%s</h3>" % _e(_g(T.KText("c_bericht.letzte_messungen"))))
      z.append(tab)
      # Temperaturverlauf des jüngsten Vorgangs mit Temperaturwerten / temperature of the latest run with data
      for r in rows:
         if r["messdatei"] and os.path.exists(r["messdatei"]):
            img = VER.temperaturbild(r["messdatei"], BILD_BREITE, 240, 2.5, sprache=_SP[0])
            if img is not None:
               schl = "temp_%d" % len(bilder)
               bilder[schl] = img
               z.append("<p style='margin:8px 0 2px 0'><b>%s</b></p>" % _e(_u(T.KText("c_bericht.temperaturverlauf")) % (
                  _tag(r["ende"]), _u(_pn094(r["programm"])))))
               z.append("<p><img src='bild://%s' width='%d' height='240'></p>" % (schl, BILD_BREITE))
               break
   z.append("<p style='color:gray;font-size:8pt'>%s</p>" % _e(_u(
      T.KText("c_bericht.grundlage_aufgezeichnete_vorgaenge_kapaz"))
      % e.get("vorgaenge", 0)))
   return "".join(z)


def _satz_uebersicht(nummern):
   """Übersichtstabelle für einen Satz (eine Zeile je Akku). / overview table for a set (one row per battery)."""
   from .akkudb import akku
   z = ["<table cellspacing=0 cellpadding=3 width='100%' border=1 style='border-collapse:collapse;border-color:#bbb'>",
        "<tr style='background:#eee'>" + "".join("<th align=left>%s</th>" % _e(_g(k)) for k in (
           T.KText("c_bericht.akku"), T.KText("c_bericht.bezeichnung"), T.KText("c_bericht.akkutyp"), T.KText("c_bericht.kapazitaet"), T.KText("c_bericht.ri_je_zelle"), T.KText("c_bericht.zustand"))) + "</tr>"]
   for nr in nummern:
      a = akku(nr)
      if a is None:
         z.append("<tr><td>%s</td><td colspan=5>%s</td></tr>" % (_e(nr),
                                                                 _e(_u(T.KText("c_bericht.erfasst_3"))))); continue
      st, wort, farbe, e = GES.kurzbewertung(nr)
      d = VER.daten(nr, bewertung=e) if e else None
      kap = ri = ""
      if d and d["kap"]:
         t, ah, p = d["kap"][-1]
         kap = "%s Ah" % _zahl(ah) + ((" (%d %%)" % round(p)) if p is not None else "")
      if d and d["ri"]:
         ri = "%s mΩ" % _zahl(d["ri"][-1][1] * 1000, 0)
      z.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td style='color:%s'>%s</td></tr>" % (
         _e(nr), _e(a["bezeichnung"]), _e(a["vname"]), _e(kap), _e(ri), farbe, _e(_u(wort))))
   z.append("</table>")
   return "".join(z)


def bericht_html(nummern, titel=None, sprache=None):
   """HTML des Berichts und die eingebetteten Bilder {Name: QImage}. sprache: Sprachcode (Mac-App 0.9.1; Vorgabe
   Programmsprache). / HTML of the report and the embedded images {name: QImage}. sprache: language code (default:
   program language)."""
   alt = _SP[0]
   _SP[0] = _sprache(sprache)
   try:
      return _bericht_html(nummern, titel)
   finally:
      _SP[0] = alt


def _bericht_html(nummern, titel=None):
   """Ganzes Berichts-HTML samt Bildern für einen Akku oder einen Satz.
   the whole report HTML with its images for one battery or a set."""
   VER._app()
   nummern = [str(n) for n in nummern]
   bilder = {}
   heute = datetime.date.today().strftime(_datumsformat())
   if len(nummern) == 1:
      kopf = titel or _u(T.KText("c_bericht.akkubericht"))
   else:
      kopf = titel or _u(T.KText("c_bericht.bericht_ueber_satz_aus")) % len(nummern)
   z = ["<html><body style='font-family:Helvetica, Arial, sans-serif; font-size:10pt'>",
        "<h1 style='margin-bottom:2px'>%s</h1>" % _e(kopf),
        "<p style='color:#555;margin-top:0'>%s</p>" % _e(_u(T.KText("c_bericht.erstellt_am_2")) % (heute, APP_NAME,
                                                                                                   MAC_VERSION))]
   if len(nummern) > 1:
      z.append("<h3>%s</h3>" % _e(_g(T.KText("begriffe.uebersicht"))))
      z.append(_satz_uebersicht(nummern))
      erster = False
   else:
      erster = True
   for i, nr in enumerate(nummern):
      z.append(_akku_html(nr, bilder, erster and i == 0))
   z.append("</body></html>")
   return "".join(z), bilder


def erzeugen(nummern, ziel_pfad, titel=None, gast=False, sprache=None):
   """PDF-Bericht für einen oder mehrere Akkus schreiben.  Liefert (ziel_pfad, seiten). gast=True: ohne eigene Daten.
   sprache (Mac-App 0.9.1): Sprachcode; Vorgabe Programmsprache, die API reicht die Sprache des Aufrufers durch.
   Write the PDF report for one or more batteries.  Returns (target path, pages). gast=True: without own data.
   sprache: language code; default program language, the API passes the caller's language."""
   from .alccore import MAC_VERSION
   if not nummern:
      raise ValueError("%s / %s" % T.beide("c_bericht.keine_akkus"))
   sp = _sprache(sprache)
   _GAST[0] = bool(gast)
   alt = _SP[0]
   _SP[0] = sp
   try:
      inhalt, bilder = bericht_html(nummern,
                                    titel or (_u(T.KText("c_bericht.akkubericht_besitzer")) if gast else None), sp)
      pdf_titel = (_u(T.KText("c_bericht.akkubericht_2")) % ", ".join(str(n) for n in nummern))[:200]
   finally:
      _GAST[0] = False
      _SP[0] = alt
   return html_als_pdf(inhalt, bilder, ziel_pfad, pdf_titel, sprache=sp)


def html_als_pdf(inhalt, bilder, ziel_pfad, titel, sprache=None):
   """HTML (mit Bildern bild://name) seitenweise als A4-PDF mit Fußzeile schreiben (auch für das Prüfprotokoll).
   sprache (Mac-App 0.9.1): Sprache der Fußzeile, Vorgabe Programmsprache.
   Write HTML (with images bild://name) as A4 PDF with footer (also used for the test record).
   sprache: language of the footer, default program language."""
   from .alccore import MAC_VERSION
   from . import texte as T
   sp = _sprache(sprache)
   w = QtGui.QPdfWriter(ziel_pfad)
   w.setResolution(300)
   w.setCreator("%s %s" % (APP_NAME, MAC_VERSION))
   w.setTitle(titel)
   w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.A4))
   w.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Millimeter)
   k = w.resolution() / 25.4
   breite, hoehe = w.width(), w.height()
   rand, fuss = RAND_MM * k, FUSS_MM * k
   koerper = QtCore.QSizeF(breite - 2 * rand, hoehe - 2 * rand - fuss)
   doc = QtGui.QTextDocument()
   doc.documentLayout().setPaintDevice(w)
   f = QtGui.QFont("Helvetica"); f.setPointSize(10)
   doc.setDefaultFont(f)
   for name, img in bilder.items():
      doc.addResource(QtGui.QTextDocument.ImageResource, QtCore.QUrl("bild://" + name), img)
   doc.setHtml(inhalt)
   doc.setPageSize(koerper)
   doc.setDocumentMargin(0)
   seiten = doc.pageCount()
   heute = datetime.date.today().strftime("%d.%m.%Y" if sp == "de" else T._sprachwert(sp, "datum", "%Y-%m-%d"))
   p = QtGui.QPainter(w)
   ff = QtGui.QFont("Helvetica"); ff.setPointSizeF(7.5)
   for i in range(seiten):
      if i:
         w.newPage()
      p.save()
      p.translate(rand, rand - i * koerper.height())
      doc.drawContents(p, QtCore.QRectF(0, i * koerper.height(), koerper.width(), koerper.height()))
      p.restore()
      p.save()
      p.setFont(ff)
      p.setPen(QtGui.QColor("#777"))
      y = hoehe - rand - fuss * 0.4
      p.drawLine(QtCore.QPointF(rand, y - fuss * 0.55), QtCore.QPointF(breite - rand, y - fuss * 0.55))
      r = QtCore.QRectF(rand, y - fuss * 0.5, breite - 2 * rand, fuss)
      p.drawText(r, QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop, T.uebersetzen(T.KText("c_bericht.erstellt_am"),
                                                                            sp) % (heute, APP_NAME, MAC_VERSION))
      p.drawText(r, QtCore.Qt.AlignRight | QtCore.Qt.AlignTop, T.uebersetzen(T.KText("c_bericht.seite"), sp) % (i + 1,
                                                                                                                seiten))
      p.restore()
   p.end()
   return ziel_pfad, seiten


# --------------------------------------------------------------------------- Dialog
class BerichtDialog(QtWidgets.QDialog):
   """Akkus wählen und den Bericht als PDF sichern / choose batteries and save the report as PDF."""

   def __init__(self, parent=None, nummern=None, gast=None):
      """Baut den Dialog (Akkuliste, Überschrift, Gast-Schalter). / builds the dialog (battery list, title, guest switch)."""
      super().__init__(parent)
      self.setWindowTitle(T.t("c_bericht.bericht_als_pdf_2"))
      self.setMinimumWidth(560)
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_bericht.bericht_stammdaten_zustand_verlaufsdiagr"))
      t.setWordWrap(True)
      lay.addWidget(t)
      form = QtWidgets.QFormLayout()
      zeile = QtWidgets.QHBoxLayout()
      self.nummern = QtWidgets.QLineEdit(", ".join(nummern or []))
      self.nummern.setPlaceholderText(T.t("c_bericht.akkunummern_durch_komma_leerzeichen"))
      zeile.addWidget(self.nummern, 1)
      b = QtWidgets.QPushButton(T.t("c_bericht.hinzufuegen")); b.clicked.connect(self._hinzu); zeile.addWidget(b)
      form.addRow(T.t("c_bericht.akkus"), zeile)
      self.titel = QtWidgets.QLineEdit(); self.titel.setPlaceholderText(T.t("c_bericht.leer_akkubericht_bzw_bericht"))
      form.addRow(T.t("c_bericht.ueberschrift"), self.titel)
      # Mac-App 0.7.0: Bericht für den Besitzer eines Gastakkus (ohne eigene Daten) / report for a guest's owner
      self.gast = QtWidgets.QCheckBox(T.t("c_bericht.bericht_besitzer_gastakku_ohne"))
      if gast is None:
         try:
            from . import gast as G
            gast = bool(nummern) and all(G.ist_gast(n) for n in nummern)
         except Exception:
            gast = False
      self.gast.setChecked(bool(gast))
      form.addRow(self.gast)
      lay.addLayout(form)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      bb.addButton(T.t("c_bericht.sichern_unter"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)

   def _liste(self):
      import re
      return [t for t in re.split(r"[,;\s]+", self.nummern.text()) if t]

   def _hinzu(self):
      """Einen Akku auswählen und an die Liste anhängen. / pick a battery and append it to the list."""
      from .akkudb import akku_waehlen
      nr = akku_waehlen(self, T.t("c_bericht.bericht"), T.t("c_bericht.welchen_akku_aufnehmen"))
      if nr and nr not in self._liste():
         self.nummern.setText(", ".join(self._liste() + [nr]))

   def speichern(self):
      """Eingaben prüfen, Zieldatei erfragen und das PDF erzeugen. / check the input, ask for a file and create the PDF."""
      from .akkudb import nummer_belegt
      liste = self._liste()
      if not liste:
         QtWidgets.QMessageBox.information(self, T.t("c_bericht.bericht"),
                                           T.t("c_bericht.mindestens_akkunummer_angeben")); return
      fehlt = [n for n in liste if not nummer_belegt(n)]
      if fehlt:
         QtWidgets.QMessageBox.information(self, T.t("c_bericht.bericht"),
                                           T.t("c_bericht.erfasst") % ", ".join(fehlt)); return
      liste = [nummer_belegt(n) for n in liste]
      try:
         from . import plattform
         ordner = plattform.dokumente_ordner()
         teil = plattform.dateiname_teil("-".join(liste[:4]) + ("…" if len(liste) > 4 else ""))
      except Exception:
         ordner, teil = os.path.expanduser("~"), "-".join(liste[:4])
      # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
      # 0.9.3 (eighth Windows test): suggested file name in the program language
      from . import texte as _TXT
      vorschlag = os.path.join(ordner, _TXT.t("dateiname.akkubericht", teil=teil, datum=datetime.date.today().isoformat()))
      # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ statt automatisch öffnen / two buttons instead of auto-open
      from .speichern import speichern_unter, oeffnen_falls
      pfad, oeffnen = speichern_unter(self, T.KText("c_bericht.bericht_sichern"), vorschlag, "PDF (*.pdf)", "pdf")
      if not pfad:
         return
      if not pfad.lower().endswith(".pdf"):
         pfad += ".pdf"
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         erzeugen(liste, pfad, self.titel.text().strip() or None, gast=self.gast.isChecked())
      except Exception as e:
         QtWidgets.QApplication.restoreOverrideCursor()
         QtWidgets.QMessageBox.warning(self, T.t("c_bericht.bericht"),
                                       T.t("c_bericht.bericht_konnte_erzeugt") % e); return
      QtWidgets.QApplication.restoreOverrideCursor()
      oeffnen_falls(pfad, oeffnen)
      self.accept()


def bericht_dialog(parent, nummern=None, gast=None):
   """Bericht-Dialog öffnen (nummern vorbelegt; gast=True: für den Besitzer) / open the report dialog."""
   return BerichtDialog(parent, nummern, gast).exec()


def einrichten(alc, menu):
   """Menüpunkt „Bericht als PDF …“ anlegen. / adds the menu item for the PDF report."""
   a = menu.addAction(T.t("c_bericht.bericht_als_pdf"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: bericht_dialog(alc.ui))
   alc.bericht_aktion = a
   return a
