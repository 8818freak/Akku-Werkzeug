#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Druckfassung eines HTML-Dokuments mit Fußzeile auf jeder Seite
# („Seite X von Y · Mathias Akku-Werkzeug Ver. <Fassung> · Stand <Datum>“) für die PDF-Erzeugung mit Chrome.
# Mac app 0.9.2: print copy of an HTML document with a footer on every page
# ("Page X of Y · Mathias Akku-Werkzeug Ver. <version> · as of <date>") for PDF generation with Chrome.
#
# Die Fußzeile kommt über CSS-Seitenränder (@page @bottom-center mit counter(page)/counter(pages)); das Original
# bleibt unverändert (es wird auch im Programm angezeigt). Die Kopie liegt neben dem Original, damit relative
# Bildpfade stimmen, und wird vom aufrufenden Skript wieder gelöscht.
# The footer uses CSS page margin boxes; the original stays unchanged (it is also shown in the program). The copy
# sits next to the original so relative image paths work, and the calling script deletes it again.
#
# Aufruf / usage: pdf_fusszeile.py <Original.html> <Kopie.html> <de|en> <Fassung> <JJJJ-MM-TT>
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import html
import re
import sys

NAME = "Mathias Akku-Werkzeug"
MONATE_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def fusstext(sprache, fassung, datum):
   """Text der Fußzeile vor/nach den Seitenzählern. / footer text around the page counters."""
   j, m, t = datum.split("-")
   if sprache == "en":
      stand = "as of %d %s %s" % (int(t), MONATE_EN[int(m) - 1], j)
      return "Page ", " of ", " · %s Ver. %s · %s" % (NAME, fassung, stand)
   return "Seite ", " von ", " · %s Ver. %s · Stand %s.%s.%s" % (NAME, fassung, t, m, j)


def css(sprache, fassung, datum):
   """Zusätzlicher Stilblock mit der Fußzeile. / additional style block with the footer."""
   a, b, c = fusstext(sprache, fassung, datum)
   q = lambda s: '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')
   return ("<style>/* Fußzeile für den Druck / print footer (werkzeuge/pdf_fusszeile.py) */\n"
           # Mac-App 0.9.3: A4 statt der Chrome-Vorgabe US Letter / 0.9.3: A4 instead of Chrome's default US Letter
           "@page { size: A4; margin-bottom: 18mm;\n"
           "  @bottom-center { content: %s counter(page) %s counter(pages) %s;\n"
           "    font-family: -apple-system, 'Helvetica Neue', Arial, sans-serif; font-size: 8pt; color: #555; } }\n"
           "</style>\n" % (q(a), q(b), q(c)))


def ziel_anker(text):
   """Mac-App 0.9.4: unsichtbare Verweise auf jeden Anker (id) des Dokuments. Chrome legt benannte PDF-Ziele nur
   für Anker an, auf die das Dokument selbst verweist; Querverweise aus anderen Handbüchern (werkzeuge/
   pdf_verweise.py, GoToR mit benanntem Ziel) brauchen aber jedes Ziel. Die Verweise stehen in einem nicht
   angezeigten Block, erzeugen also weder Text noch Verweisflächen.
   0.9.4: invisible links to every anchor (id) of the document. Chrome creates named PDF destinations only for
   anchors the document links to itself; cross references from other manuals need every destination. The links
   sit in a block that is not displayed, so they produce neither text nor link areas."""
   ids = sorted(set(html.unescape(i) for i in re.findall(r'\sid="([^"]+)"', text)))
   if not ids:
      return ""
   return ('<div style="display:none" aria-hidden="true"><!-- PDF-Ziele / PDF destinations -->%s</div>\n'
           % "".join('<a href="#%s"></a>' % html.escape(i, quote=True) for i in ids))


def main(argv):
   """Liest das Original, fügt den Stilblock vor </head> ein und schreibt die Kopie.
   reads the original, inserts the style block before </head> and writes the copy."""
   if len(argv) != 5:
      print(__doc__ or "pdf_fusszeile.py <Original.html> <Kopie.html> <de|en> <Fassung> <JJJJ-MM-TT>")
      return 2
   quelle, ziel, sprache, fassung, datum = argv
   with open(quelle, encoding="utf-8") as fh:
      text = fh.read()
   zusatz = css(sprache, fassung, datum)
   i = text.lower().rfind("</head>")
   text = text[:i] + zusatz + text[i:] if i >= 0 else zusatz + text
   anker = ziel_anker(text)
   j = text.lower().rfind("</body>")
   text = text[:j] + anker + text[j:] if j >= 0 else text + anker
   with open(ziel, "w", encoding="utf-8") as fh:
      fh.write(text)
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
