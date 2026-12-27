# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Etiketten als ZPL II für Zebra- und kompatible Thermodrucker (roh, ohne Druckertreiber)
# Mac app 0.6.0: labels as ZPL II for Zebra and compatible thermal printers (raw, no printer driver)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Ungetestet an echter Hardware. Grundlage ist dieselbe Anordnung wie für PDF (etiketten_bauform.anordnen); der
# DataMatrix-Code wird vom Drucker selbst erzeugt (^BX, ECC 200) mit ganzzahliger Modulgröße in Druckpunkten, Text mit
# der eingebauten Schrift 0 (^A0). EPL-Drucker (ältere Zebra LP/TLP) bitte über ihren CUPS-/Windows-Treiber als PDF.
# untested on real hardware; same layout as the PDF; the printer renders the DataMatrix (^BX) itself.
#
from . import etiketten_bauform as EB


def _feld(t):
   """ZPL-Feldinhalt: Steuerzeichen ^ und ~ entfernen, nur druckbares ASCII/Latin-1, höchstens 60 Zeichen.
   ZPL field data: remove the control characters ^ and ~, keep only printable ASCII/Latin-1, at most 60 characters."""
   t = "".join(c for c in str(t) if c not in "^~" and (32 <= ord(c) < 256))
   return t[:60]


def zpl(nummern, cfg, daten=None, dpi=None, kopien=1):
   """ZPL-Text für alle Nummern (je Etikett ein ^XA…^XZ-Block). / ZPL text for all numbers."""
   dpi = float(dpi or EB.dpi_fuer(cfg))
   k = dpi / 25.4
   aus = []
   for nr in nummern:
      d = (daten or {}).get(nr) if isinstance(daten, dict) and nr in (daten or {}) else daten
      lay = EB.anordnen(nr, cfg, d if isinstance(d, dict) else None)
      b, h = int(round(lay["b"] * k)), int(round(lay["h"] * k))
      z = ["^XA", "^CI28", "^PW%d" % b, "^LL%d" % h, "^LH0,0", "^PQ%d" % max(1, int(kopien or 1))]
      for it in lay["items"]:
         if it["art"] == "code":
            punkte = max(1, int(it.get("punkte") or round(it["modul"] * k)))
            x = int(round((it["x"] + it["ruhe"] * it["modul"]) * k))
            y = int(round((it["y"] + it["ruhe"] * it["modul"]) * k))
            z.append("^FO%d,%d^BXN,%d,200^FD%s^FS" % (x, y, punkte, _feld(it["text"])))
         elif it["art"] == "text":
            hh = max(10, int(round(it["h"] * k * 0.85)))
            text = _feld(it["text"])
            if it.get("rot") == 90:
               # nach oben lesend (B = 270°): Feldursprung oben links des gedrehten Kastens
               laenge = min(it["b"], 0.6 * it["h"] * len(text)) * k
               z.append("^FO%d,%d^A0B,%d,%d^FD%s^FS" % (int(round(it["x"] * k)), int(round(it["y"] * k - laenge)),
                                                         hh, int(hh * 0.8), text))
            else:
               z.append("^FO%d,%d^A0N,%d,%d^FB%d,1,0,L^FD%s^FS" % (int(round(it["x"] * k)), int(round(it["y"] * k)),
                                                                   hh, int(hh * 0.8), int(it["b"] * k), text))
      z.append("^XZ")
      aus.append("\n".join(z))
   return "\n".join(aus) + "\n"
