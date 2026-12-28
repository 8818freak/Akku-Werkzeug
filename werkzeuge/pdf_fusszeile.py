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
   with open(ziel, "w", encoding="utf-8") as fh:
      fh.write(text)
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
