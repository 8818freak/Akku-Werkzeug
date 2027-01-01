#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lexikon_erzeugen.py – Mac-App 0.9.3: Ladelexikon aus EINER Quelle (src/pyalc7t/Manual/lexikon/lexikon.toml).
lexikon_erzeugen.py – Mac app 0.9.3: charging lexicon from ONE source (src/pyalc7t/Manual/lexikon/lexikon.toml).

DE: Erzeugt
    1. die Hilfeseiten Manual/lexikon/lexikon.de.html und lexikon.en.html (im Programm über das Hilfefenster, auf der
       Webseite unter /hilfe/lexikon/…), mit <span class="fassung"> wie die Handbücher (werkzeuge/handbuch_fassung.py),
    2. mit --pdf die PDFs DE/EN wie werkzeuge/handbuecher_pdf.sh (Chrome ohne Fenster, Lesezeichen aus den Überschriften,
       Fußzeile „Seite X von Y · Mathias Akku-Werkzeug Ver. <Fassung> · Stand <Datum>“ über werkzeuge/pdf_fusszeile.py),
       abgelegt in Manual/lexikon/ mit dem Namensschema der Handbücher; mit --archiv <Ordner> zusätzlich Kopien im
       Archiv-Namensschema („Mathias Akku-Werkzeug Ver. <V> Ladelexikon [EN ]JJJJ-MM-#00-00#.pdf“),
    3. die CMS-Seiten veroeffentlichung/ladelexikon_cms.html (DE) und ladelexikon_en_cms.html (EN; wie alle *_cms.html
       nicht im Git) für telefonanleitungen.de (e107): nur Inline-Stile, keine style/nav/figure/section/main/p-Tags,
       keine class-Attribute, nur Zeichen aus Windows-1252 (kein →, kein U+2212, kein Δ/Ω), Bilder mit max-width:100%; height:auto.
    Vorher prüft es die Quelle (Verweise, Pflichtfelder, alte Rechtschreibung) und nachher die CMS-Seiten (Selbsttest).
    Kein Netzzugriff, kein Qt.
EN: Builds the help pages (DE/EN), with --pdf the PDFs (headless Chrome like the manuals, footer on every page), with
    --archiv copies in the archive naming scheme, and the CMS pages for the e107 web site. It checks the source first
    (references, required fields, old German spelling) and the CMS pages afterwards (self-check). No network, no Qt.

Aufruf / usage:
    venv/bin/python3 werkzeuge/lexikon_erzeugen.py [--fassung X.Y.Z] [--stand JJJJ-MM-TT] [--pdf] [--archiv <Ordner>]
                                                   [--pruefen]
    --fassung  Fassung für PDFs und CMS (Vorgabe: MAC_VERSION aus alccore.py); die Hilfeseiten tragen immer MAC_VERSION,
               damit test_handbuchfassung092 stimmt – handbuch_fassung.py zieht sie beim Bau nach.
               version for PDFs and CMS (default MAC_VERSION); the help pages always carry MAC_VERSION.
    --pruefen  nur Quelle prüfen, nichts schreiben / only check the source, write nothing.
Lizenz / licence: dieses Werkzeug GPL v2 oder später wie das Programm; der erzeugte Lexikontext CC BY-SA 4.0.
this tool GPL v2 or later like the program; the generated lexicon text CC BY-SA 4.0.
"""
import datetime
import glob
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

W = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(W)
SRC = os.path.join(PROJEKT, "src")
MANUAL = os.path.join(SRC, "pyalc7t", "Manual")
ORDNER = os.path.join(MANUAL, "lexikon")
QUELLE = os.path.join(ORDNER, "lexikon.toml")
ARCHIVLINKS = os.path.join(SRC, "pyalc7t", "akkuvorlagen", "archivlinks.toml")
VEROEFF = os.path.join(PROJEKT, "veroeffentlichung")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NAME = "Mathias Akku-Werkzeug"
TITEL_DATEI = "Ladelexikon"          # Dateiname wie HANDBUCH_TITEL in pyalc7tmain.py / file name as in pyalc7tmain
# Mac-App 0.9.3: Download-Zeile auf Seite 1 wie in den Handbüchern (gleiche Adresse, gleicher Stil).
# 0.9.3: download line on page 1 as in the manuals (same address, same style).
DOWNLOAD_URL = "https://github.com/8818freak/Akku-Werkzeug/releases"
DOWNLOAD_STIL = "font-size:12pt;margin:6pt 0;padding:4pt 8pt;background:#eef5ec;border-left:4px solid #3a8a3a"
MONATE_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# DE: Wörter in neuer Rechtschreibung, die im deutschen Text nicht vorkommen dürfen (alte Rechtschreibung gefordert).
# EN: words in reformed German spelling that must not appear in the German text (old spelling required).
NEUE_SCHREIBUNG = re.compile(
   r"\b(dass|muss|müsst|lässt|läss|schluss\w*|\w+schluss\w*|\w*mess(gerät|wert|daten|ung\w*?gerät)\w*|prozess\w*|"
   r"bisschen|tipp|potenzial\w*|platzier\w*|aufwändig|fass|fluss|\w+fluss)\b", re.I)

# DE: feste Texte der Ausgaben je Sprache. / EN: fixed texts of the outputs per language.
T = {
   "de": dict(
      untertitel="Ladelexikon", unterzeile="Akku- und Ladewissen von A bis Z",
      fassung="Fassung", stand="Stand", inhalt="Inhalt", hinweise="Zum Gebrauch",
      sachgebiete="Begriffe nach Sachgebieten", az="Begriffe von A bis Z", quellen="Quellen",
      beispiel="Beispiel", programm="Im Programm", siehe="Siehe auch", quelle="Quellen", en="englisch",
      verweis="siehe", original="Original", archiv="Archivkopie", norm="Norm, nicht frei im Netz",
      intern="im Programm unter Hilfe", glossar="Im Glossar der Bedienungsanleitung",
      anzahl="{n} Begriffe in sieben Sachgebieten",
      einleitung=(
         "Dieses Lexikon erklärt die Fachwörter rund um Akkus und Ladegeräte, die im Programm, in seinen Anleitungen und "
         "in den Gerätebeschreibungen vorkommen. Jeder Eintrag hat eine Kurzerklärung, eine ausführlichere Beschreibung, "
         "wo es paßt ein Beispiel, einen Hinweis, wie das Programm damit umgeht, Verweise auf verwandte Begriffe und "
         "Quellen."),
      vorsicht=(
         "Alle Zahlen sind vorsichtige Richtwerte. Wo Quellen sich widersprechen, steht der vorsichtigere Wert, oft mit "
         "„etwa“. Maßgeblich ist immer das Datenblatt des Akkus und die Anleitung des Ladegeräts."),
      programmbegriffe=(
         "Wörter, die nur das Programm benutzt (Gastakku, Ladelotse, Ladeplan, Zugangsschlüssel …), erklärt das "
         "Glossar der Bedienungsanleitung."),
      polung=("Niemals verpolt anschließen! Ein falsch herum angeschlossener Akku beschädigt sofort mindestens den "
              "Gerätekanal. Das kann weder das Ladegerät noch das Programm verhindern."),
      fuss=("Mathias Akku-Werkzeug · Ladelexikon · Fassung {fassung} · Stand {stand}. Das Programm ist freie Software "
            "unter der GNU General Public License, Version 2 oder später."),
      lizenz="Text: © 2026 Mathias Herbers (8818freak), Lizenz CC BY-SA 4.0",
      lizenz_url="https://creativecommons.org/licenses/by-sa/4.0/deed.de",
      glossar_link="Glossar der Bedienungsanleitung",
      herunterladen="Herunterladen:"),
   "en": dict(
      untertitel="Charging lexicon", unterzeile="Battery and charging knowledge from A to Z",
      fassung="Version", stand="as of", inhalt="Contents", hinweise="How to use this lexicon",
      sachgebiete="Terms by subject", az="Terms from A to Z", quellen="Sources",
      beispiel="Example", programm="In the program", siehe="See also", quelle="Sources", en="German",
      verweis="see", original="original", archiv="archived copy", norm="standard, not freely available online",
      intern="in the program under Help", glossar="In the user manual's glossary",
      anzahl="{n} terms in seven subjects",
      einleitung=(
         "This lexicon explains the technical terms about batteries and chargers that appear in the program, its manuals "
         "and the device descriptions. Every entry has a short explanation, a longer description, an example where "
         "useful, a note on how the program handles it, links to related terms and sources."),
      vorsicht=(
         "All figures are cautious guidelines. Where sources disagree, the more cautious value is given, often marked "
         "“about”. The battery's data sheet and the charger's manual always take precedence."),
      programmbegriffe=(
         "Words used only by the program (guest battery, charging pilot, charging plan, access token …) are explained in "
         "the user manual's glossary."),
      polung=("Never connect with reversed polarity! A battery connected the wrong way round immediately damages at "
              "least the device channel. Neither the charger nor the program can prevent this."),
      fuss=("Mathias Akku-Werkzeug · Charging lexicon · version {fassung} · as of {stand}. The program is free software "
            "under the GNU General Public License, version 2 or later."),
      lizenz="Text: © 2026 Mathias Herbers (8818freak), licensed under CC BY-SA 4.0",
      lizenz_url="https://creativecommons.org/licenses/by-sa/4.0/",
      glossar_link="user manual's glossary",
      herunterladen="Download:"),
}


# ------------------------------------------------------------------------------------------------ Quelle laden
def programmfassung():
   """MAC_VERSION aus alccore.py (ohne Import, also ohne Qt). / MAC_VERSION from alccore.py (no import, no Qt)."""
   with open(os.path.join(SRC, "pyalc7t", "alccore.py"), encoding="utf-8") as f:
      m = re.search(r'^MAC_VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
   if not m:
      raise SystemExit("MAC_VERSION nicht gefunden / not found")
   return m.group(1)


def laden(pfad=QUELLE):
   """Liest lexikon.toml. / reads lexikon.toml."""
   with open(pfad, "rb") as f:
      return tomllib.load(f)


def archivlinks():
   """Zuordnung Original → Archivkopie aus archivlinks.toml; fehlt die Datei, ist die Zuordnung leer.
   map of original → archived copy from archivlinks.toml; if the file is missing the map is empty."""
   try:
      with open(ARCHIVLINKS, "rb") as f:
         return tomllib.load(f).get("links", {})
   except OSError:
      return {}


def _alle_texte(b, sprache):
   """Alle Textfelder eines Eintrags in einer Sprache. / all text fields of an entry in one language."""
   s = b.get(sprache, {})
   aus = [s.get(k, "") for k in ("name", "kurz", "text", "beispiel", "programm")]
   aus += list(s.get("auch", []))
   return [x for x in aus if x]


def pruefen(d):
   """Prüft die Quelle; liefert (Fehler, Warnungen). / checks the source; returns (errors, warnings)."""
   fehler, warn = [], []
   ids = [b.get("id") for b in d.get("begriff", [])]
   if len(ids) != len(set(ids)):
      fehler.append("doppelte id / duplicate id: %s" % sorted({i for i in ids if ids.count(i) > 1}))
   kats = d.get("kategorien", {})
   for b in d.get("begriff", []):
      i = b.get("id", "?")
      if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", i or ""):
         fehler.append("%s: id nur a-z, 0-9, - / id only a-z, 0-9, -" % i)
      if b.get("kat") not in kats:
         fehler.append("%s: unbekannte Kategorie / unknown category %r" % (i, b.get("kat")))
      for sp in ("de", "en"):
         for k in ("name", "kurz", "text"):
            if not b.get(sp, {}).get(k):
               fehler.append("%s: %s.%s fehlt / missing" % (i, sp, k))
      for k in ("beispiel", "programm"):
         if bool(b.get("de", {}).get(k)) != bool(b.get("en", {}).get(k)):
            fehler.append("%s: %s nur in einer Sprache / only in one language" % (i, k))
      for y in b.get("siehe", []):
         if y not in ids:
            fehler.append("%s: siehe → unbekannt / unknown %s" % (i, y))
         if y == i:
            fehler.append("%s: verweist auf sich selbst / refers to itself" % i)
      for q in (x.split(":", 1)[0] for x in b.get("quellen", [])):
         if q not in d.get("quellen", {}):
            fehler.append("%s: unbekannte Quelle / unknown source %s" % (i, q))
      for t in _alle_texte(b, "de"):
         for m in NEUE_SCHREIBUNG.finditer(t):
            fehler.append("%s: neue Rechtschreibung? / reformed spelling? „%s“" % (i, m.group(0)))
         # DE: Zahlen bis zwanzig im Fließtext in Worten – nur Warnung, Meßwerte mit Einheit sind erlaubt.
         # EN: numbers up to twenty in words in running text – warning only, measurements with units are fine.
         for m in re.finditer(r"(?<![\d,./×°-])\b([1-9]|1\d|20)\b(?![,.]\d)(?!\s*(?:%|V\b|mV|A\b|mA|Ah|mAh|Wh|mWh|"
                              r"°|h\b|mm|Ω|mΩ|C\b|kHz|K\b|S\b|P\b|×|/|-|–|—|Stunden|=)|\s*[-–]\s*\d)", t):
            if not re.search(r"(Kapitel|chapter|Kanal|channel|Firmware|FW|IEC|Teil|ELVjournal|ALC|ALM|MC|Li-|Ver)\s*\S*$",
                             t[:m.start()]):
               warn.append("%s: Zahl „%s“ in Ziffern? … %s …" % (i, m.group(1), t[max(0, m.start() - 25):m.end() + 15]))
   for q, v in d.get("quellen", {}).items():
      if not v.get("titel_de") or not v.get("titel_en"):
         fehler.append("Quelle %s: Titel fehlt / title missing" % q)
   return fehler, warn


# ------------------------------------------------------------------------------------------------ Hilfsfunktionen
def sortschluessel(s):
   """Deutscher Sortierschlüssel: Umlaute wie die Grundbuchstaben, Zeichen am Anfang werden übersprungen.
   German sort key: umlauts sort like the base letters and the leading symbols are skipped."""
   s = s.lower()
   for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
      s = s.replace(a, b)
   return re.sub(r"^[^a-z0-9]+", "", s)


def buchstabe(s):
   """Gruppe im A–Z-Teil: Anfangsbuchstabe, Ziffern als „0–9“. / group in the A–Z part: initial, digits as "0–9"."""
   k = sortschluessel(s)
   if not k:
      return "#"
   return "0–9" if k[0].isdigit() else k[0].upper()


def datum_text(datum, sprache):
   """Datum JJJJ-MM-TT als Text, deutsch „27.12.2026“ und englisch „27 Dec 2026“.
   the date YYYY-MM-DD as text, German "27.12.2026" and English "27 Dec 2026"."""
   j, m, t = datum.split("-")
   if sprache == "en":
      return "%d %s %s" % (int(t), MONATE_EN[int(m) - 1], j)
   return "%s.%s.%s" % (t, m, j)


def e(s):
   """HTML-Maskierung. / HTML escaping."""
   return html.escape(s, quote=True)


def eintraege(d, sprache):
   """Liste (Sortierschlüssel, Art, Eintrag, Text) für den A–Z-Teil: Begriffe und Verweiswörter („auch“).
   list for the A–Z part: terms and cross-reference words."""
   aus, namen = [], set()
   for b in d["begriff"]:
      s = b[sprache]
      aus.append((sortschluessel(s.get("sort") or s["name"]), "begriff", b, s["name"]))
      namen.add(sortschluessel(s["name"]))
   for b in d["begriff"]:
      s = b[sprache]
      haupt = sortschluessel(s.get("sort") or s["name"])
      for a in s.get("auch", []):
         k = sortschluessel(a)
         # DE: Verweis nur, wenn er an anderer Stelle stünde als der Eintrag selbst.
         # EN: cross-reference only if it would stand elsewhere than the entry itself.
         if k[:4] == haupt[:4] or k in namen:
            continue
         aus.append((k, "verweis", b, a))
   aus.sort(key=lambda x: (x[0], 0 if x[1] == "begriff" else 1))
   # DE: doppelte Verweiswörter (gleiches Wort, gleiches Ziel) entfernen. / EN: drop duplicate cross-references.
   gesehen, rein = set(), []
   for x in aus:
      sch = (x[1], x[3].lower(), x[2]["id"])
      if sch not in gesehen:
         gesehen.add(sch)
         rein.append(x)
   return rein


def quellverweis(x, qnr, sprache):
   """Verweis „[n]“ bzw. mit Seitenangabe „[n, S. 12]“ (Quelle „schlüssel:12“) als Link.
   reference "[n]" or with a page "[n, p. 12]" (source "key:12") as a link."""
   k, _, seite = x.partition(":")
   zusatz = (", %s %s" % ("S." if sprache == "de" else "p.", seite)) if seite else ""
   return '<a href="#q-%s">[%d%s]</a>' % (k, qnr[k], e(zusatz))


def kategorien(d):
   """Kategorien in ihrer Reihenfolge. / categories in their order."""
   return sorted(d["kategorien"].items(), key=lambda kv: kv[1].get("reihenfolge", 99))


def quellen_nummern(d):
   """Nummer je Quelle (Reihenfolge der Datei). / number per source (file order)."""
   return {k: i + 1 for i, k in enumerate(d["quellen"].keys())}


def quelle_links(q, sprache, links, ziel):
   """(Titel, [(Text, URL)]) einer Quelle für die Ausgabe ziel ∈ app|pdf|cms. / title and links of a source."""
   t = T[sprache]
   titel = q["titel_" + sprache]
   aus = []
   if q.get("art") == "intern":
      if q.get("intern") and ziel == "app":
         aus.append((t["intern"], "../" + q["intern"].format(sprache=sprache)))
      elif q.get("intern"):
         titel += " (" + t["intern"] + ")"
      return titel, aus
   if q.get("art") == "norm":
      return titel + " – " + t["norm"], aus
   url = q.get("url")
   if url:
      aus.append((t["original"], url))
      arch = q.get("archiv") or links.get(url)
      if arch and arch != url:
         aus.append((t["archiv"], arch))
   return titel, aus


# ------------------------------------------------------------------------------------------------ Hilfeseite / PDF
STIL = """body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 11pt; line-height: 1.4; color: #222; }
h1 { font-size: 20pt; color: #1f4f8f; margin-bottom: 2pt; }
h2 { font-size: 15pt; color: #1f4f8f; border-bottom: 1px solid #9ab; margin-top: 18pt; }
h3 { font-size: 13pt; color: #234; margin-top: 14pt; border-bottom: 1px dotted #9ab; }
h4 { font-size: 11pt; color: #1f4f8f; margin: 10pt 0 1pt 0; }
.en { color: #555; font-weight: normal; font-size: 9.5pt; }
.kurz { font-weight: bold; margin: 2pt 0; }
.text { margin: 2pt 0; }
.bsp, .prog, .siehe, .quelle { margin: 2pt 0; font-size: 10pt; }
.prog { background: #e8f3ff; border-left: 4px solid #3a7bd5; padding: 2pt 6pt; }
.siehe, .quelle { color: #444; }
.verweis { margin: 4pt 0; color: #444; }
.kat { margin: 2pt 0 8pt 0; }
.abc { font-size: 12pt; margin: 6pt 0; }
.hinweis { background: #fff6d8; border-left: 4px solid #e0b000; padding: 4pt 8pt; }
.tip { background: #e8f3ff; border-left: 4px solid #3a7bd5; padding: 4pt 8pt; }
.inhalt a, .kat a, .abc a { text-decoration: none; }
a { color: #1f4f8f; }
img { max-width: 100%; height: auto; }
.titelseite .zeile { color: #555; font-size: 13pt; margin-top: -6pt; }
.gross { font-size: 16pt; color: #1f4f8f; font-weight: bold; margin-top: 2pt; }
@media print {
  @page { size: A4; margin: 18mm 16mm 18mm 16mm; }
  body { font-size: 10.5pt; }
  .titelseite { min-height: 225mm; break-after: page; page-break-after: always; }
  .titelseite h1 { font-size: 30pt; margin-top: 50mm; }
  .titelseite .gross { font-size: 22pt; color: #1f4f8f; font-weight: bold; margin-top: 4pt; }
  h2 { page-break-before: always; break-before: page; }
  h2.erste { page-break-before: avoid; break-before: avoid; }
  h2, h3, h4 { page-break-after: avoid; break-after: avoid; }
  .eintrag { page-break-inside: avoid; break-inside: avoid; }
  .kat { page-break-inside: avoid; }
}"""


def lizenz_html(t, wandeln):
   """Lizenzzeile „Text: © … CC BY-SA 4.0 – <Link>“; wandeln = e (Hilfe/PDF) oder cms_text (CMS).
   licence line "Text: © … CC BY-SA 4.0 – <link>"; wandeln = e (help/PDF) or cms_text (CMS)."""
   return '%s – <a href="%s">%s</a>' % (wandeln(t["lizenz"]), e(t["lizenz_url"]), e(t["lizenz_url"]))


def html_seite(d, sprache, fassung, stand, ziel="app"):
   """Hilfeseite (ziel=app) bzw. Druckvorlage für das PDF (ziel=pdf). / help page or print source for the PDF."""
   t = T[sprache]
   links = archivlinks()
   qnr = quellen_nummern(d)
   alle = eintraege(d, sprache)
   ids = {b["id"]: b for b in d["begriff"]}
   anderes = "en" if sprache == "de" else "de"
   o = []
   w = o.append
   w('<!DOCTYPE html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n' % sprache)
   w("<title>%s – %s</title>\n<style>\n%s\n</style>\n</head>\n<body>\n\n" % (NAME, t["untertitel"], STIL))
   w("<!-- Erzeugt von werkzeuge/lexikon_erzeugen.py aus lexikon.toml – nicht von Hand ändern. -->\n")
   w("<!-- Generated by werkzeuge/lexikon_erzeugen.py from lexikon.toml – do not edit by hand. -->\n\n")
   # DE: Titelseite (im Druck eigene Seite). / EN: title page (own page in print).
   w('<div class="titelseite">\n')
   w('<p class="kopf"><img src="../gemeinsam/kopf.png" alt="" style="height:22mm;width:auto"></p>\n')
   w("<h1>%s</h1>\n" % NAME)
   w('<p class="gross">%s</p>\n<p class="zeile">%s</p>\n' % (e(t["untertitel"]), e(t["unterzeile"])))
   # Mac-App 0.9.4: Stand in <span class="stand">, damit handbuch_fassung.py ihn beim Bau setzen kann
   # 0.9.4: date in <span class="stand"> so that handbuch_fassung.py can set it when building
   w('<p>%s <span class="fassung">%s</span> · %s <span class="stand">%s</span><br>%s</p>\n' % (
      t["fassung"], e(fassung), t["stand"], datum_text(stand, sprache), e(t["anzahl"].format(n=len(d["begriff"])))))
   # DE: Mac-App 0.9.3: Download-Zeile wie in den Handbüchern. / EN: 0.9.3: download line as in the manuals.
   w('<p class="download" style="%s"><b>%s</b> <a href="%s">%s</a></p>\n' % (
      DOWNLOAD_STIL, e(t["herunterladen"]), DOWNLOAD_URL, e(DOWNLOAD_URL.split("://", 1)[1])))
   w('<p class="hinweis"><b>%s</b></p>\n' % e(t["polung"]))
   # DE: Impressum mit Lizenz des Textes. / EN: imprint with the licence of the text.
   w('<p style="color:#555;font-size:9.5pt">%s</p>\n' % lizenz_html(t, e))
   w("</div>\n\n")
   # DE: Gebrauch und Inhalt. / EN: usage and contents.
   w('<h2 class="erste" id="gebrauch">%s</h2>\n' % t["hinweise"])
   w("<p>%s</p>\n" % e(t["einleitung"]))
   w('<p class="tip">%s</p>\n' % e(t["vorsicht"]))
   gl = "../bedienung/bedienung.%s.html#glossar" % sprache
   if ziel == "app":
      w("<p>%s</p>\n" % e(t["programmbegriffe"]).replace(
         e(t["glossar_link"]), '<a href="%s">%s</a>' % (gl, e(t["glossar_link"])), 1))
   else:
      w("<p>%s</p>\n" % e(t["programmbegriffe"]))
   w('<div class="inhalt">\n<h3>%s</h3>\n<ol>\n' % t["inhalt"])
   w('<li><a href="#sachgebiete">%s</a><ol>\n' % t["sachgebiete"])
   for k, v in kategorien(d):
      w('<li><a href="#kat-%s">%s</a></li>\n' % (k, e(v[sprache])))
   w("</ol></li>\n")
   w('<li><a href="#a-z">%s</a></li>\n' % t["az"])
   w('<li><a href="#quellen">%s</a></li>\n</ol>\n</div>\n\n' % t["quellen"])
   # DE: Sachgebiete. / EN: subjects.
   w('<h2 id="sachgebiete">1. %s</h2>\n' % t["sachgebiete"])
   for k, v in kategorien(d):
      bs = sorted((b for b in d["begriff"] if b["kat"] == k),
                  key=lambda b: sortschluessel(b[sprache].get("sort") or b[sprache]["name"]))
      w('<h3 id="kat-%s">%s (%d)</h3>\n<p class="kat">' % (k, e(v[sprache]), len(bs)))
      w(" · ".join('<a href="#%s">%s</a>' % (b["id"], e(b[sprache]["name"])) for b in bs))
      w("</p>\n")
   # DE: A bis Z. / EN: A to Z.
   gruppen = []
   for x in alle:
      g = buchstabe(x[0])
      if not gruppen or gruppen[-1][0] != g:
         gruppen.append((g, []))
      gruppen[-1][1].append(x)
   w('\n<h2 id="a-z">2. %s</h2>\n' % t["az"])
   w('<p class="abc">%s</p>\n' % " ".join('<a href="#abc-%s">%s</a>' % (_gid(g), e(g)) for g, _ in gruppen))
   for g, xs in gruppen:
      w('<h3 id="abc-%s">%s</h3>\n' % (_gid(g), e(g)))
      for _, art, b, text in xs:
         s = b[sprache]
         if art == "verweis":
            w('<p class="verweis">%s → %s <a href="#%s">%s</a></p>\n' % (e(text), t["verweis"], b["id"], e(s["name"])))
            continue
         w('<div class="eintrag" id="%s">\n' % b["id"])
         w('<h4>%s <span class="en">(%s: %s)</span></h4>\n' % (e(s["name"]), t["en"], e(b[anderes]["name"])))
         w('<p class="kurz">%s</p>\n<p class="text">%s</p>\n' % (e(s["kurz"]), e(s["text"])))
         if s.get("beispiel"):
            w('<p class="bsp"><i>%s:</i> %s</p>\n' % (t["beispiel"], e(s["beispiel"])))
         if s.get("programm"):
            w('<p class="prog"><b>%s:</b> %s</p>\n' % (t["programm"], e(s["programm"])))
         if b.get("siehe"):
            w('<p class="siehe">%s: %s</p>\n' % (t["siehe"], ", ".join(
               '<a href="#%s">%s</a>' % (y, e(ids[y][sprache]["name"])) for y in b["siehe"])))
         if b.get("quellen"):
            w('<p class="quelle">%s: %s</p>\n' % (t["quelle"], " ".join(
               quellverweis(x, qnr, sprache) for x in sorted(b["quellen"], key=lambda x: qnr[x.split(":", 1)[0]]))))
         if b.get("glossar") and ziel == "app":
            w('<p class="quelle">%s: <a href="%s">%s</a></p>\n' % (t["glossar"], gl, e(b["glossar"])))
         w("</div>\n")
   # DE: Quellen. / EN: sources.
   w('\n<h2 id="quellen">3. %s</h2>\n<ol>\n' % t["quellen"])
   for k, q in d["quellen"].items():
      titel, ls = quelle_links(q, sprache, links, ziel)
      w('<li id="q-%s">%s%s</li>\n' % (k, e(titel), "".join(
         ' · <a href="%s">%s</a>' % (e(u), e(n)) for n, u in ls)))
   w("</ol>\n")
   w('\n<p style="margin-top:20pt;color:#555;font-size:9.5pt">%s<br>%s</p>\n\n</body>\n</html>\n' % (t["fuss"].format(
      fassung='<span class="fassung">%s</span>' % e(fassung),
      stand='<span class="stand">%s</span>' % datum_text(stand, sprache)), lizenz_html(t, e)))
   return "".join(o)


def _gid(g):
   """Anker-Name einer Buchstabengruppe. / anchor name of a letter group."""
   return "ziffern" if g == "0–9" else g.lower()


# ------------------------------------------------------------------------------------------------ CMS (e107)
CMS_ERSATZ = (("−ΔU", "-Delta-U"), ("−ΔV", "-Delta-V"), ("ΔU", "Delta-U"), ("ΔV", "Delta-V"), ("Δ", "Delta "),
              ("−", "-"), ("→", "->"), ("mΩ", "mOhm"), ("Ω", "Ohm"), ("≈", "ca."), ("≤", "<="), ("≥", ">="))
CMS_VERBOTEN_TAGS = ("style", "nav", "figure", "figcaption", "section", "main", "p", "script")


def cms_text(s):
   """Text CMS-tauglich machen (nur Windows-1252), dann maskieren. / make text CMS-safe (cp1252 only), then escape."""
   for a, b in CMS_ERSATZ:
      s = s.replace(a, b)
   return e(s)


def cms_seite(d, sprache, fassung, stand):
   """CMS-Seite (beschreibung_cms-Stil): nur div/span/strong/em/h2–h4/a/br/small, Inline-Stile.
   CMS page: only div/span/strong/em/h2–h4/a/br/small, inline styles."""
   t = T[sprache]
   links = archivlinks()
   qnr = quellen_nummern(d)
   alle = eintraege(d, sprache)
   ids = {b["id"]: b for b in d["begriff"]}
   anderes = "en" if sprache == "de" else "de"
   LEER = "<div>&nbsp;</div>\n"
   H = 'style="color: #1f4f8f;"'
   KLEIN = 'style="font-size: small; color: #444;"'
   o = []
   w = o.append
   w("<div>\n")
   w('<div><strong><span style="font-size: medium;">%s – %s</span></strong></div>\n' % (NAME, cms_text(t["untertitel"])))
   w("<div>%s · %s %s · %s %s</div>\n" % (cms_text(t["unterzeile"]), t["fassung"], e(fassung), t["stand"],
                                          datum_text(stand, sprache)))
   w("<div %s>%s</div>\n" % (KLEIN, lizenz_html(t, cms_text)))
   w(LEER)
   w("<div>%s</div>\n" % cms_text(t["einleitung"]))
   w(LEER)
   w('<div style="background: #fff6d8; border-left: 4px solid #e0b000; padding: 4px 8px;"><strong>%s</strong></div>\n'
     % cms_text(t["polung"]))
   w(LEER)
   w('<div style="background: #e8f3ff; border-left: 4px solid #3a7bd5; padding: 4px 8px;">%s %s</div>\n' % (
      cms_text(t["vorsicht"]), cms_text(t["programmbegriffe"])))
   w(LEER)
   # DE: Sachgebiete. / EN: subjects.
   w('<div id="sachgebiete"><h2 %s>%s</h2></div>\n' % (H, t["sachgebiete"]))
   for k, v in kategorien(d):
      bs = sorted((b for b in d["begriff"] if b["kat"] == k),
                  key=lambda b: sortschluessel(b[sprache].get("sort") or b[sprache]["name"]))
      w("<div><strong>%s</strong> (%d)</div>\n" % (cms_text(v[sprache]), len(bs)))
      w("<div>%s</div>\n" % " &middot; ".join('<a href="#%s">%s</a>' % (b["id"], cms_text(b[sprache]["name"]))
                                              for b in bs))
      w(LEER)
   # DE: A bis Z. / EN: A to Z.
   gruppen = []
   for x in alle:
      g = buchstabe(x[0])
      if not gruppen or gruppen[-1][0] != g:
         gruppen.append((g, []))
      gruppen[-1][1].append(x)
   w('<div id="a-z"><h2 %s>%s</h2></div>\n' % (H, t["az"]))
   w("<div>%s</div>\n" % " ".join('<a href="#abc-%s">%s</a>' % (_gid(g), cms_text(g)) for g, _ in gruppen))
   for g, xs in gruppen:
      w('<div id="abc-%s"><h3 %s>%s</h3></div>\n' % (_gid(g), H, cms_text(g)))
      for _, art, b, text in xs:
         s = b[sprache]
         if art == "verweis":
            w('<div %s>%s -&gt; %s <a href="#%s">%s</a></div>\n' % (KLEIN, cms_text(text), t["verweis"], b["id"],
                                                                     cms_text(s["name"])))
            continue
         w('<div id="%s" style="margin: 10px 0 6px 0;">\n' % b["id"])
         w('<div><strong><span style="color: #1f4f8f;">%s</span></strong> <small>(%s: %s)</small></div>\n' % (
            cms_text(s["name"]), t["en"], cms_text(b[anderes]["name"])))
         w("<div><strong>%s</strong></div>\n<div>%s</div>\n" % (cms_text(s["kurz"]), cms_text(s["text"])))
         if s.get("beispiel"):
            w("<div><em>%s:</em> %s</div>\n" % (t["beispiel"], cms_text(s["beispiel"])))
         if s.get("programm"):
            w('<div style="background: #e8f3ff; border-left: 4px solid #3a7bd5; padding: 2px 6px;"><strong>%s:</strong>'
              ' %s</div>\n' % (t["programm"], cms_text(s["programm"])))
         if b.get("siehe"):
            w("<div %s>%s: %s</div>\n" % (KLEIN, t["siehe"], ", ".join(
               '<a href="#%s">%s</a>' % (y, cms_text(ids[y][sprache]["name"])) for y in b["siehe"])))
         if b.get("quellen"):
            w("<div %s>%s: %s</div>\n" % (KLEIN, t["quelle"], " ".join(
               quellverweis(x, qnr, sprache) for x in sorted(b["quellen"], key=lambda x: qnr[x.split(":", 1)[0]]))))
         w("</div>\n")
   w(LEER)
   w('<div id="quellen"><h2 %s>%s</h2></div>\n<ol>\n' % (H, t["quellen"]))
   for k, q in d["quellen"].items():
      titel, ls = quelle_links(q, sprache, links, "cms")
      w('<li id="q-%s">%s%s</li>\n' % (k, cms_text(titel), "".join(
         ' &middot; <a title="%s" href="%s" rel="external">%s</a>' % (cms_text(n), e(u), cms_text(n)) for n, u in ls)))
   w("</ol>\n")
   w(LEER)
   w("<div %s>%s<br>%s</div>\n" % (KLEIN, cms_text(t["fuss"].format(fassung=fassung, stand=datum_text(stand, sprache))),
                                   lizenz_html(t, cms_text)))
   w("</div>\n")
   return "".join(o)


def cms_pruefen(text):
   """Selbsttest der CMS-Seite; liefert Liste der Verstöße. / self-check of the CMS page; returns violations."""
   f = []
   for tag in CMS_VERBOTEN_TAGS:
      if re.search(r"<\s*/?\s*%s\b" % tag, text, re.I):
         f.append("verbotener Tag / forbidden tag <%s>" % tag)
   if re.search(r"\sclass\s*=", text, re.I):
      f.append("class-Attribut / class attribute")
   for zeichen in ("→", "−", "Δ", "Ω"):
      if zeichen in text:
         f.append("Zeichen / character %r (U+%04X)" % (zeichen, ord(zeichen)))
   for i, z in enumerate(text):
      try:
         z.encode("cp1252")
      except UnicodeEncodeError:
         f.append("nicht in Windows-1252 / not in cp1252: %r (U+%04X) bei / at %d" % (z, ord(z), i))
         if len(f) > 20:
            break
   for m in re.finditer(r"<img\b[^>]*>", text, re.I):
      tag = m.group(0).replace(" ", "")
      if "max-width:100%" not in tag or "height:auto" not in tag:
         f.append("Bild ohne max-width:100%; height:auto / image without responsive style")
      if re.search(r"\s(width|height)\s*=", m.group(0)):
         f.append("Bild mit festem width/height / image with fixed size")
   ids = set(re.findall(r'\sid="([^"]+)"', text))
   for ziel in re.findall(r'href="#([^"]+)"', text):
      if ziel not in ids:
         f.append("Sprungziel fehlt / anchor missing: #%s" % ziel)
   return f


# ------------------------------------------------------------------------------------------------ PDF
def pdf_name(fassung, monat, sprache):
   """Dateiname im Handbuch-Schema (wie pyalc7tmain.handbuch_pdf). / file name in the manual scheme."""
   return "%s %s V %s%s %s.pdf" % (NAME, TITEL_DATEI, fassung, " [EN]" if sprache == "en" else "", monat)


def archiv_name(fassung, monat, sprache):
   """Dateiname im Archiv-Schema (wie dist/Fassung …). / file name in the archive scheme."""
   return "%s Ver. %s %s%s %s-#00-00#.pdf" % (NAME, fassung, TITEL_DATEI, " EN" if sprache == "en" else "", monat)


def pdf_erzeugen(d, sprache, fassung, stand, monat, scratch):
   """Ein PDF erzeugen (Chrome ohne Fenster, eigenes Profil, nur Datei). / make one PDF (headless Chrome, file only)."""
   druck = os.path.join(ORDNER, ".pdfvorlage_lexikon.%s.html" % sprache)
   kopie = os.path.join(ORDNER, ".pdfdruck_lexikon.%s.html" % sprache)
   ziel = os.path.join(ORDNER, pdf_name(fassung, monat, sprache))
   with open(druck, "w", encoding="utf-8") as f:
      f.write(html_seite(d, sprache, fassung, stand, ziel="pdf"))
   try:
      r = subprocess.run([sys.executable, os.path.join(W, "pdf_fusszeile.py"), druck, kopie, sprache, fassung, stand])
      if r.returncode:
         raise SystemExit("pdf_fusszeile.py fehlgeschlagen / failed")
      if os.path.exists(ziel):
         os.remove(ziel)
      subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                      "--user-data-dir=" + os.path.join(scratch, "chromeprof"), "--no-first-run",
                      "--generate-pdf-document-outline", "--run-all-compositor-stages-before-draw",
                      "--virtual-time-budget=10000", "--print-to-pdf=" + ziel, "file://" + kopie],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
   finally:
      for p in (druck, kopie):
         if os.path.exists(p):
            os.remove(p)
   if not os.path.exists(ziel):
      raise SystemExit("PDF nicht erzeugt / not created: " + ziel)
   subprocess.run(["xattr", "-c", ziel])
   return ziel


# ------------------------------------------------------------------------------------------------ Hauptteil
def schreiben(pfad, text):
   """Datei schreiben (UTF-8, nur bei Änderung). / write a file (UTF-8, only if changed)."""
   try:
      with open(pfad, encoding="utf-8") as f:
         if f.read() == text:
            return False
   except OSError:
      pass
   with open(pfad, "w", encoding="utf-8") as f:
      f.write(text)
   return True


def main(argv):
   """Befehlszeile auswerten und alles erzeugen. / parse the command line and build everything."""
   fassung = stand = archiv = None
   mit_pdf = nur_pruefen = False
   i = 0
   while i < len(argv):
      a = argv[i]
      if a == "--fassung":
         fassung = argv[i + 1]; i += 1
      elif a == "--stand":
         stand = argv[i + 1]; i += 1
      elif a == "--archiv":
         archiv = argv[i + 1]; i += 1
      elif a == "--pdf":
         mit_pdf = True
      elif a == "--pruefen":
         nur_pruefen = True
      else:
         print(__doc__)
         return 2
      i += 1
   prog = programmfassung()
   fassung = fassung or prog
   stand = stand or datetime.date.today().isoformat()
   monat = stand[:7]
   d = laden()
   fehler, warn = pruefen(d)
   for x in warn:
      print("Warnung / warning:", x)
   if fehler:
      for x in fehler:
         print("FEHLER / ERROR:", x)
      return 1
   zahl = {k: sum(1 for b in d["begriff"] if b["kat"] == k) for k, _ in kategorien(d)}
   print("Quelle geprüft / source checked: %d Begriffe / terms %s" % (len(d["begriff"]), zahl))
   if nur_pruefen:
      return 0
   # DE: Hilfeseiten mit der Programmfassung (handbuch_fassung.py setzt sie beim Bau). / EN: help pages with MAC_VERSION.
   for sp in ("de", "en"):
      p = os.path.join(ORDNER, "lexikon.%s.html" % sp)
      print(("geschrieben / written: " if schreiben(p, html_seite(d, sp, prog, stand)) else "unverändert / unchanged: ")
            + p)
   # DE: CMS-Seiten mit Selbsttest. / EN: CMS pages with self-check.
   os.makedirs(VEROEFF, exist_ok=True)
   for sp, n in (("de", "ladelexikon_cms.html"), ("en", "ladelexikon_en_cms.html")):
      text = cms_seite(d, sp, fassung, stand)
      f = cms_pruefen(text)
      if f:
         for x in f:
            print("CMS-FEHLER / CMS ERROR (%s):" % sp, x)
         return 1
      p = os.path.join(VEROEFF, n)
      schreiben(p, text)
      print("CMS-Selbsttest bestanden / CMS self-check passed: " + p)
   if mit_pdf:
      scratch = tempfile.mkdtemp(prefix="lexikon_pdf_")
      try:
         # DE: ältere Lexikon-PDFs im Ordner entfernen (nur eigene Dateien). / EN: remove older lexicon PDFs.
         for alt in glob.glob(os.path.join(ORDNER, "%s %s V *.pdf" % (NAME, TITEL_DATEI))):
            if os.path.basename(alt) not in (pdf_name(fassung, monat, "de"), pdf_name(fassung, monat, "en")):
               os.remove(alt)
         for sp in ("de", "en"):
            ziel = pdf_erzeugen(d, sp, fassung, stand, monat, scratch)
            print("PDF:", ziel)
         # DE: 0.9.4: Verweise richtigstellen und prüfen (kein file://, kein absoluter Pfad, Ziele vorhanden)
         # EN: 0.9.4: fix and check links (no file://, no absolute path, destinations present)
         if W not in sys.path:
            sys.path.insert(0, W)
         import pdf_verweise
         if pdf_verweise.alle(os.path.dirname(ORDNER), ["lexikon"]):
            return 1
         for sp in ("de", "en"):
            ziel = os.path.join(ORDNER, pdf_name(fassung, monat, sp))
            if archiv:
               os.makedirs(archiv, exist_ok=True)
               a = os.path.join(archiv, archiv_name(fassung, monat, sp))
               shutil.copyfile(ziel, a)
               print("Archivkopie / archive copy:", a)
      finally:
         shutil.rmtree(scratch, ignore_errors=True)
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
