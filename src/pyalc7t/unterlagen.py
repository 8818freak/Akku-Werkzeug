# -*- coding: utf-8 -*-
"""
unterlagen.py – Mac-App 0.9.2: „Unterlagen und Artikel“ je Ladegerät (Anleitungen aller Fassungen, Firmware/Software,
ELVjournal-Artikel mit Heftangabe), je Eintrag Archivkopie und Original.
unterlagen.py – Mac app 0.9.2: "documents and articles" per charger (instructions of all versions, firmware/software,
ELVjournal articles with issue), per entry archived copy and original.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Die Daten stehen in akkuvorlagen/geraeteunterlagen.toml (erzeugt von werkzeuge/unterlagen_erzeugen.py aus der
    Linkliste, im Paket mitgeliefert). Das Programm fragt dafür NIE das Netz ab; Links öffnen sich erst auf Klick.
    Einträge „bewußt nicht verlinkt“ und „öffentlich nicht mehr erhältlich“ erscheinen nur als Angabe ohne Link.
EN: the data is in geraeteunterlagen.toml (generated from the link list, shipped). The program NEVER accesses the
    network for it; links open only when clicked. Entries "deliberately not linked" / "no longer publicly available"
    appear as text without a link.
"""
import html
import os
import tomllib

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "akkuvorlagen", "geraeteunterlagen.toml")
FORMAT = "akku-werkzeug-geraeteunterlagen"
_CACHE = {}
_ART = {"Bauanleitung": "bauanleitung", "Bedienungsanleitung": "bedienungsanleitung", "Infosheet": "infosheet",
        "ELVjournal": "elvjournal", "Datenblatt": "datenblatt", "Firmware": "firmware", "Treiber": "treiber",
        "Software": "software", "Schaltplan": "schaltplan"}


def laden(pfad=None, neu=False):
   """Alle Einträge der Datei (fehlt oder kaputt: leer). / all entries of the file (missing or broken: empty)."""
   pfad = pfad or DATEI
   if pfad in _CACHE and not neu:
      return _CACHE[pfad]
   try:
      with open(pfad, "rb") as fh:
         d = tomllib.load(fh)
      l = [dict(e) for e in d.get("eintrag", []) if isinstance(e, dict)] if d.get("format") == FORMAT else []
   except (OSError, ValueError):
      l = []
   _CACHE[pfad] = l
   return l


def _sicher(url):
   """Nur http(s)-Adressen gelten als Link, alles andere wird verworfen. / only http(s) addresses count as links,
   anything else is dropped."""
   u = str(url or "").strip()
   return u if u.startswith(("https://", "http://")) else ""


def _links(paare, sprache_):
   """Liste der Links mit Beschriftung, leere Adressen fallen weg. / list of the links with a label, empty
   addresses are dropped."""
   from . import texte as T
   return [dict(text=T.t("unterlagen." + k, sprache_), url=_sicher(u)) for k, u in paare if _sicher(u)]


def fuer(treiber, sprache_=None):
   """Unterlagen eines Treibers: dict(dokumente=[…], artikel=[…]); jeder Eintrag mit titel, zusatz, links=[{text,
   url}] und hinweis (nicht verlinkt / nicht öffentlich). Reihenfolge wie in der Datei (nach Art und Fassung).
   documents of a driver: dict(documents, articles); each entry with title, suffix, links and note."""
   from . import texte as T
   dok, art = [], []
   for e in laden():
      if treiber not in (e.get("treiber") or []):
         continue
      hinweis = ""
      if e.get("nicht_verlinkt"):
         hinweis = T.t("unterlagen.nicht_verlinkt", sprache_)
      elif e.get("nicht_oeffentlich"):
         hinweis = T.t("unterlagen.nicht_oeffentlich", sprache_)
      if e.get("art") == "dokument":
         a = T.t("unterlagen.art_" + _ART.get(e.get("dokumentart", ""), "sonstiges"), sprache_)
         dok.append(dict(titel=e.get("titel", ""), zusatz=" · ".join(x for x in (a, e.get("fassung", "")) if x),
                         links=[] if hinweis else _links((("archiv", e.get("archiv")), ("original", e.get("original"))),
                                                          sprache_), hinweis=hinweis))
      elif e.get("art") == "artikel":
         teil = T.t("unterlagen.teil", sprache_, teil=e.get("teil", "")) if e.get("teil") else ""
         art.append(dict(titel=" – ".join(x for x in (e.get("reihe", ""), teil) if x), zusatz=e.get("heft", ""),
                         links=[] if hinweis else _links((
                            ("seite", e.get("seite")), ("archiv", e.get("seite_archiv")),
                            ("artikel_pdf", e.get("pdf")), ("archiv", e.get("pdf_archiv")),
                            ("heft_pdf", e.get("heft_pdf")), ("heft_archiv", e.get("heft_pdf_archiv"))), sprache_),
                         hinweis=hinweis))
   return dict(dokumente=dok, artikel=art)


def geraeteinfo(treiber, sprache_=None):
   """Mac-App 0.9.4 (nach der Testfassung): Geräteinfo aus der Treiberdatei – dict(vertriebsnamen=[{name, hersteller,
   bestellnr, quelle}], ausfuehrungen=[{name, bestellnr, anbindung, anbindung_text, hinweis}], firmware=dict(bekannt=
   [{version, datum, neu, quelle}], abgedeckt, geprueft=[…], geprueft_text), bezugsquellen=[{titel, url, art, art_text,
   geprueft, geprueft_text}]). Nur Daten des Treibers, keine Netzabfrage; Links sind nur http(s).
   0.9.4 (after the test build): device info from the driver file (sales names, versions, firmware known/covered/
   checked, sources). Driver data only, no network access; links are http(s) only."""
   from . import texte as T, treiberdatei as TD, firmware as FW, merkmale as MK
   sp = "en" if str(sprache_ or T.sprache()).lower().startswith("en") else "de"
   leer = dict(vertriebsnamen=[], ausfuehrungen=[], firmware=dict(bekannt=[], abgedeckt="", geprueft=[],
                                                                  geprueft_text="", oem_hinweis="", eignung=""), bezugsquellen=[])
   try:
      b = TD.beschreibung(treiber) if isinstance(treiber, str) else treiber
   except Exception:
      b = None
   if b is None:
      return leer
   d = b.daten
   x = lambda e, k: str(e.get(k + "_en") or e.get(k) or "") if sp == "en" else str(e.get(k) or "")
   vn = [dict(name=str(e.get("name", "")), hersteller=str(e.get("hersteller", "")), bestellnr=str(e.get("bestellnr", "")),
              quelle=str(e.get("quelle", ""))) for e in d.get("vertriebsnamen") or [] if isinstance(e, dict)]
   au = []
   for e in d.get("ausfuehrungen") or []:
      if not isinstance(e, dict):
         continue
      an = str(e.get("anbindung", ""))
      au.append(dict(name=x(e, "name"), bestellnr=str(e.get("bestellnr", "")), anbindung=an,
                     anbindung_text=T.t("merkmal_wert." + an, sp) if an in MK.KATALOG["anbindung"].werte() else "", hinweis=x(e, "hinweis")))
   fw = FW.daten(b) or {}
   bk = [dict(version=str(e.get("version", "")), datum=str(e.get("datum", "")), neu=x(e, "neu"),
              eignung=x(e, "eignung"), quelle=str(e.get("quelle", ""))) for e in fw.get("bekannt") or []
         if isinstance(e, dict)]
   ab = fw.get("abgedeckt_en") if sp == "en" and fw.get("abgedeckt_en") else fw.get("abgedeckt")
   gp = FW.geprueft_liste(fw)
   bq = []
   for e in d.get("bezugsquellen") or []:
      if not isinstance(e, dict) or not _sicher(e.get("url")):
         continue
      g = e.get("geprueft") or ""
      bq.append(dict(titel=x(e, "titel"), url=_sicher(e.get("url")), art=str(e.get("art", "")),
                     art_text=T.t("c_fmt094.art_" + str(e.get("art") or "sonstiges"), sp),
                     geprueft=g, geprueft_text=T.t("c_fmt094.geprueft_am", sp, datum=g) if g else
                     T.t("c_fmt094.nicht_geprueft", sp)))
   return dict(vertriebsnamen=vn, ausfuehrungen=au,
               firmware=dict(bekannt=bk, abgedeckt=("; ".join(ab) if isinstance(ab, list) else str(ab or "")),
                             geprueft=gp, geprueft_text=", ".join(gp) if gp else T.t("c_fmt094.keine_geprueft", sp)
                             if bk or ab else "",
                             # 0.9.4: OEM-Gerät, Gleichheit mit dem Original angenommen (nur Hinweis) / OEM notice
                             oem_hinweis=T.t("c_fmt094.oem_annahme", sp) if fw.get("oem_annahme") is True else "",
                             eignung=x(fw, "eignung")),
               bezugsquellen=bq)


def _info_html(treiber, sprache_):
   """Geräteinfo als HTML-Abschnitte (leer, wenn der Treiber nichts dazu enthält). / device info as HTML sections."""
   from . import texte as T
   e = html.escape
   g = geraeteinfo(treiber, sprache_)
   z = []
   if g["vertriebsnamen"]:
      z.append("<h3>%s</h3><ul>" % e(T.t("c_fmt094.vertriebsnamen", sprache_)))
      for v in g["vertriebsnamen"]:
         s = "<b>%s</b>" % e(v["name"])
         zusatz = " · ".join(y for y in (v["hersteller"], T.t("c_fmt094.bestellnr", sprache_, nr=v["bestellnr"])
                                        if v["bestellnr"] else "") if y)
         if zusatz:
            s += " <span style='color:gray'>(%s)</span>" % e(zusatz)
         if v["quelle"]:
            s += "<br><i>%s</i>" % e(T.t("c_fmt094.quelle", sprache_, quelle=v["quelle"]))
         z.append("<li>%s</li>" % s)
      z.append("</ul>")
   if g["ausfuehrungen"]:
      z.append("<h3>%s</h3><ul>" % e(T.t("c_fmt094.ausfuehrungen", sprache_)))
      for a in g["ausfuehrungen"]:
         s = "<b>%s</b>" % e(a["name"])
         if a["bestellnr"]:
            s += " <span style='color:gray'>(%s)</span>" % e(T.t("c_fmt094.bestellnr", sprache_, nr=a["bestellnr"]))
         if a["anbindung_text"]:
            s += "<br>%s" % e(T.t("c_fmt094.anbindung", sprache_, wert=a["anbindung_text"]))
         if a["hinweis"]:
            s += "<br><i>%s</i>" % e(a["hinweis"])
         z.append("<li>%s</li>" % s)
      z.append("</ul>")
   fw = g["firmware"]
   if fw["bekannt"] or fw["abgedeckt"] or fw["geprueft"]:
      z.append("<h3>%s</h3>" % e(T.t("c_fmt094.firmware", sprache_)))
      if fw["abgedeckt"]:
         z.append("<p>%s</p>" % e(T.t("c_fmt094.abgedeckt", sprache_, wert=fw["abgedeckt"])))
      z.append("<p>%s</p>" % e(T.t("c_fmt094.geprueft", sprache_, wert=fw["geprueft_text"])))
      if fw.get("oem_hinweis"):
         z.append("<p><i>%s</i></p>" % e(fw["oem_hinweis"]))
      if fw.get("eignung"):
         z.append("<p>%s</p>" % e(fw["eignung"]))
      if fw["bekannt"]:
         z.append("<ul>")
         for v in fw["bekannt"]:
            s = "<b>%s</b>" % e(v["version"])
            if v["datum"]:
               s += " <span style='color:gray'>(%s)</span>" % e(v["datum"])
            if v["neu"]:
               s += " – %s" % e(v["neu"])
            if v.get("eignung"):
               s += " <i>(%s)</i>" % e(v["eignung"])
            if v["quelle"]:
               s += "<br><i>%s</i>" % e(T.t("c_fmt094.quelle", sprache_, quelle=v["quelle"]))
            z.append("<li>%s</li>" % s)
         z.append("</ul>")
   if g["bezugsquellen"]:
      z.append("<h3>%s</h3><ul>" % e(T.t("c_fmt094.bezugsquellen", sprache_)))
      for q in g["bezugsquellen"]:
         z.append("<li><a href='%s'>%s</a> <span style='color:gray'>(%s · %s)</span></li>" % (
            e(q["url"], quote=True), e(q["titel"]), e(q["art_text"]), e(q["geprueft_text"])))
      z.append("</ul>")
   return z


def html_text(treiber, sprache_=None):
   """HTML für das Programm (QTextBrowser, Links öffnen erst auf Klick). / HTML for the program.
   Mac-App 0.9.4: am Ende die Geräteinfo (Vertriebsnamen, Ausführungen, Firmware, Bezugsquellen).
   0.9.4: the device info at the end (sales names, versions, firmware, sources)."""
   from . import texte as T
   e = html.escape
   d = fuer(treiber, sprache_)
   z = ["<p>%s</p>" % e(T.t("unterlagen.erklaerung", sprache_))]
   if not d["dokumente"] and not d["artikel"]:
      z.append("<p><i>%s</i></p>" % e(T.t("unterlagen.keine", sprache_)))
   for titel, liste in (("unterlagen.dokumente", d["dokumente"]), ("unterlagen.artikel", d["artikel"])):
      if not liste:
         continue
      z.append("<h3>%s</h3><ul>" % e(T.t(titel, sprache_)))
      for x in liste:
         s = "<b>%s</b>" % e(x["titel"])
         if x["zusatz"]:
            s += " <span style='color:gray'>(%s)</span>" % e(x["zusatz"])
         if x["links"]:
            s += "<br>" + " · ".join("<a href='%s'>%s</a>" % (e(l["url"], quote=True), e(l["text"])) for l in x["links"])
         elif x["hinweis"]:
            s += "<br><i>%s</i>" % e(x["hinweis"])
         z.append("<li>%s</li>" % s)
      z.append("</ul>")
   z += _info_html(treiber, sprache_)
   return "\n".join(z)


def api(treiber, sprache_=None):
   """Antwort für GET /api/v1/unterlagen?treiber=… mit Titel, Erklärung und den Listen. / answer for the API with
   the title, the explanation and the lists."""
   from . import texte as T
   d = fuer(treiber, sprache_)
   d.update(treiber=treiber, titel=T.t("unterlagen.titel", sprache_), erklaerung=T.t("unterlagen.erklaerung", sprache_),
            dokumente_titel=T.t("unterlagen.dokumente", sprache_), artikel_titel=T.t("unterlagen.artikel", sprache_),
            keine=T.t("unterlagen.keine", sprache_))
   # Mac-App 0.9.4: Geräteinfo nur ERGÄNZT (neue Felder geraeteinfo, geraeteinfo_titel) / device info ADDED only
   d.update(geraeteinfo=geraeteinfo(treiber, sprache_), geraeteinfo_titel=dict(
      vertriebsnamen=T.t("c_fmt094.vertriebsnamen", sprache_), ausfuehrungen=T.t("c_fmt094.ausfuehrungen", sprache_),
      firmware=T.t("c_fmt094.firmware", sprache_), bezugsquellen=T.t("c_fmt094.bezugsquellen", sprache_),
      abgedeckt=T.t("c_fmt094.abgedeckt_kurz", sprache_), geprueft=T.t("c_fmt094.geprueft_kurz", sprache_),
      bestellnr=T.t("c_fmt094.bestellnr_kurz", sprache_)))
   return d
