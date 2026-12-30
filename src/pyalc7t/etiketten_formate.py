from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
# -*- coding: utf-8 -*-
# Mac-App 0.4.1: Etikettenformate (A4-Bögen, Rollen) ohne Qt – gemeinsam für etiketten und etiketten_bauform.
# label formats (A4 sheets, rolls) without Qt – shared by etiketten and etiketten_bauform.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

A4 = (210.0, 297.0)

# Etikettenformate: Größe b×h (mm), Papier (b, h) oder None = Einzeletikett/Rolle (Seite = Etikett),
# Raster spalten×zeilen, Ränder links/oben und Abstände zwischen den Etiketten (mm).
# Label formats: size w×h (mm), paper (w, h) or None = single label/roll (page = label),
# grid columns×rows, margins left/top and gaps between labels (mm).
FORMATE = {
   "L4730": dict(name=T.KText("vm093c.ef_l4730"), b=17.8, h=10.0, papier=A4,
                 spalten=10, zeilen=27, links=4.75, oben=13.5, abstand_x=2.5, abstand_y=0.0),
   "L4731": dict(name=T.KText("vm093c.ef_l4731"), b=25.4, h=10.0, papier=A4,
                 spalten=7, zeilen=27, links=8.6, oben=13.5, abstand_x=2.5, abstand_y=0.0),
   "3666": dict(name=T.KText("vm093c.ef_3666"), b=38.0, h=21.2, papier=A4,
                spalten=5, zeilen=13, links=10.0, oben=10.7, abstand_x=0.0, abstand_y=0.0),
   "3667": dict(name=T.KText("vm093c.ef_3667"), b=48.5, h=16.9, papier=A4,
                spalten=4, zeilen=17, links=8.0, oben=4.85, abstand_x=0.0, abstand_y=0.0),
   "3474": dict(name=T.KText("vm093c.ef_3474"), b=70.0, h=37.0, papier=A4,
                spalten=3, zeilen=8, links=0.0, oben=0.5, abstand_x=0.0, abstand_y=0.0),
   "DK-11204": dict(name=T.KText("vm093c.ef_dk11204"), b=54.0, h=17.0, papier=None,
                    spalten=1, zeilen=1, links=0.0, oben=0.0, abstand_x=0.0, abstand_y=0.0),
   "Dymo 11355": dict(name=T.KText("vm093c.ef_11355"), b=51.0, h=19.0, papier=None,
                      spalten=1, zeilen=1, links=0.0, oben=0.0, abstand_x=0.0, abstand_y=0.0),
}
STD_FORMAT = "3667"


def format_frei(breite, hoehe, papier=None, spalten=1, zeilen=1, links=0.0, oben=0.0, abstand_x=0.0, abstand_y=0.0):
   """Freies Format: Etikettengröße und (bei papier=(b, h) in mm) Bogenraster.
   Free format: label size and (with papier=(w, h) in mm) sheet grid."""
   return dict(name=T.KText("c_etiketten_formate.frei_mm") % (breite, hoehe), b=float(breite), h=float(hoehe),
               papier=tuple(papier) if papier else None, spalten=max(1, int(spalten)), zeilen=max(1, int(zeilen)),
               links=float(links), oben=float(oben), abstand_x=float(abstand_x), abstand_y=float(abstand_y))
