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


def html_text(treiber, sprache_=None):
   """HTML für das Programm (QTextBrowser, Links öffnen erst auf Klick). / HTML for the program."""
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
   return "\n".join(z)


def api(treiber, sprache_=None):
   """Antwort für GET /api/v1/unterlagen?treiber=… mit Titel, Erklärung und den Listen. / answer for the API with
   the title, the explanation and the lists."""
   from . import texte as T
   d = fuer(treiber, sprache_)
   d.update(treiber=treiber, titel=T.t("unterlagen.titel", sprache_), erklaerung=T.t("unterlagen.erklaerung", sprache_),
            dokumente_titel=T.t("unterlagen.dokumente", sprache_), artikel_titel=T.t("unterlagen.artikel", sprache_),
            keine=T.t("unterlagen.keine", sprache_))
   return d
