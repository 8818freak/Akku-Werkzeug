# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Etiketten als PDF ohne Qt – für den Dienst ohne Bildschirm (Raspberry Pi, Server)
# Mac app 0.6.0: labels as PDF without Qt – for the headless service (Raspberry Pi, server)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Eigener kleiner PDF-Schreiber (PDF 1.4, Grundschriften Helvetica/Helvetica-Bold, WinAnsi). Die Anordnung kommt aus
# etiketten_bauform.anordnen() (reines Python, mm), die Seitenaufteilung aus seitenplan() – gleich wie beim Qt-PDF.
# Breiten der Grundschriften: Adobe-Core-14-Metriken (frei verwendbar).
# own small PDF writer (PDF 1.4, base fonts, WinAnsi); layout from etiketten_bauform.anordnen().
#
import time
import zlib

from . import etiketten_bauform as EB
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

PT_JE_MM = 72.0 / 25.4

# Zeichenbreiten 32…126 (1/1000 em) / glyph widths 32…126
_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
   [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667,
    778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556,
    556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_HELV_B = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
   [333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667,
    778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611,
    611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584]
# Umlaute und Zeichen außerhalb ASCII (WinAnsi) / non-ASCII glyphs
_SONDER = {"ä": 556, "ö": 556, "ü": 556, "Ä": 667, "Ö": 778, "Ü": 722, "ß": 611, "…": 1000, "–": 556, "·": 278,
           "°": 400, "×": 584, "µ": 556, "€": 556, "é": 556, "è": 556, "ø": 611, "Ω": 768}
ASCENT, DESCENT = 0.718, 0.207


def breite(text, fett=False, groesse=1.0):
   """Textbreite in der Einheit von groesse (em × Zeichenbreite). / text width."""
   t = _HELV_B if fett else _HELV
   s = 0
   for c in text:
      o = ord(c)
      s += t[o - 32] if 32 <= o <= 126 else _SONDER.get(c, 556)
   return s / 1000.0 * groesse


def _kodieren(text):
   # DE: WinAnsi kennt kein Ω → „Ohm“; \ ( ) müssen in PDF-Zeichenketten maskiert werden.
   # EN: WinAnsi has no Ω → "Ohm"; \ ( ) must be escaped in PDF strings.
   roh = text.replace("Ω", "Ohm").encode("cp1252", "replace")
   return roh.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _passend(it):
   """(Schriftgröße mm, Text) wie in etiketten_bauform.zeichnen (verkleinern, dann kürzen). / fit text."""
   bw, bh = it["b"], it["h"]
   g = bh * 0.92
   g_min = 1.5
   while g > g_min:
      if breite(it["text"], it["fett"], g) <= bw and g * (ASCENT + DESCENT) * 1.12 <= bh * 1.05:
         break
      g *= 0.92
   g = max(g, g_min)
   text = it["text"]
   if breite(text, it["fett"], g) > bw:
      while text and breite(text + "…", it["fett"], g) > bw:
         text = text[:-1]
      text = text.rstrip() + "…"
   return g, text


def _f(x):
   return ("%.3f" % x).rstrip("0").rstrip(".") or "0"


def _etikett(ops, lay, rahmen):
   """Inhaltsoperatoren eines Etiketts in mm, y nach unten (Ursprung links oben).
      Content operators of one label in mm, y downwards (origin top left)."""
   if rahmen:
      ops.append("q 0.67 G 0.1 w 0 0 %s %s re S Q" % (_f(lay["b"]), _f(lay["h"])))
   for it in lay["items"]:
      if it["art"] == "code":
         m = it["matrix"]; n = len(m); s = it["s"]; r = it["ruhe"]
         mod = s / (n + 2 * r)
         ops.append("q 1 g %s %s %s %s re f 0 g" % (_f(it["x"]), _f(it["y"]), _f(s), _f(s)))
         x0, y0 = it["x"] + r * mod, it["y"] + r * mod
         for z in range(n):
            sp = 0
            while sp < n:
               if m[z][sp]:
                  e = sp
                  while e < n and m[z][e]:
                     e += 1
                  ops.append("%s %s %s %s re" % (_f(x0 + sp * mod), _f(y0 + z * mod), _f((e - sp) * mod), _f(mod * 1.02)))
                  sp = e
               else:
                  sp += 1
         ops.append("f Q")
      elif it["art"] == "linie":
         ops.append("q 0.59 G 0.15 w [0.6 0.6] 0 d %s %s m %s %s l S Q" % (
            _f(it["x1"]), _f(it["y1"]), _f(it["x2"]), _f(it["y2"])))
      elif it["art"] == "text":
         g, text = _passend(it)
         basis = it["h"] / 2.0 + (ASCENT - DESCENT) / 2.0 * g
         ops.append("q")
         if it["rot"] == 90:
            ops.append("0 -1 1 0 %s %s cm" % (_f(it["x"]), _f(it["y"])))     # Qt rotate(-90)
         else:
            ops.append("1 0 0 1 %s %s cm" % (_f(it["x"]), _f(it["y"])))
         ops.append("BT /%s 1 Tf %s 0 0 %s 0 %s Tm (" % ("F2" if it["fett"] else "F1", _f(g), _f(-g), _f(basis)))
         ops[-1] = ops[-1].encode("ascii") + _kodieren(text) + b") Tj ET Q"
   return ops


def seitenplan(nummern, cfg, start=0, kopien=1, daten=None):
   """(seite_mm, [[(lay, x, y, gedreht)] je Seite]) – dieselbe Aufteilung wie etiketten_bauform.pdf().
   page plan, same split as the Qt PDF."""
   cfg = dict(EB.STANDARD, **(cfg or {}))
   liste = EB.eintraege(nummern, cfg, kopien)      # 0.9.2: auch (nummer, cfg) / also (number, cfg)
   if not liste:
      raise ValueError("%s / %s" % T.beide("c_etiketten_pdf.keine_etiketten"))
   b, h, _, art = EB.groesse(cfg)
   bogen = EB._bogenformat(cfg) if art == "bogen" else None
   med = EB.MEDIEN[cfg["medium"]]
   plaetze = med.get("plaetze") if med.get("seite") else None
   seite = EB.A4 if bogen else (tuple(med["seite"]) if plaetze else (b, h))
   n_seite = bogen["spalten"] * bogen["zeilen"] if bogen else (len(plaetze) if plaetze else 1)
   pos = int(start) % n_seite if (bogen or plaetze) else 0
   seiten = [[]]
   for i, (nr, cfg_i) in enumerate(liste):
      if i > 0 and pos == 0:
         seiten.append([])
      lay = EB.anordnen(nr, cfg_i, (daten or {}).get(nr) if daten is not None else None)
      if bogen:
         sp, ze = pos % bogen["spalten"], pos // bogen["spalten"]
         seiten[-1].append((lay, bogen["links"] + sp * (bogen["b"] + bogen["abstand_x"]),
                            bogen["oben"] + ze * (bogen["h"] + bogen["abstand_y"]), False))
      elif plaetze:
         x, y = plaetze[pos]
         seiten[-1].append((lay, x, y, bool(med.get("drehen", True))))
      else:
         seiten[-1].append((lay, 0.0, 0.0, False))
      pos = (pos + 1) % n_seite
   return seite, seiten, med.get("ppd", "") if plaetze else ""


def pdf_bytes(nummern, cfg, start=0, kopien=1, rahmen=False, daten=None):
   """PDF als Bytes. Liefert (bytes, seiten, ppd). / PDF as bytes; returns (bytes, pages, ppd)."""
   seite, seiten, ppd = seitenplan(nummern, cfg, start, kopien, daten)
   W, H = seite[0] * PT_JE_MM, seite[1] * PT_JE_MM
   objekte = []                      # Index 0 = Objekt 1 / index 0 = object 1

   def neu(inhalt):
      objekte.append(inhalt)
      return len(objekte)

   katalog = neu(None); seiten_obj = neu(None)
   f1 = neu(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
   f2 = neu(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
   kinder = []
   for platz in seiten:
      ops = ["%s 0 0 %s 0 %s cm" % (_f(PT_JE_MM), _f(-PT_JE_MM), _f(H))]   # mm, y nach unten / mm, y down
      for lay, x, y, gedreht in platz:
         ops.append("q")
         if gedreht:
            ops.append("0 1 -1 0 %s %s cm" % (_f(x + lay["h"]), _f(y)))      # Qt rotate(90)
         else:
            ops.append("1 0 0 1 %s %s cm" % (_f(x), _f(y)))
         _etikett(ops, lay, rahmen)
         ops.append("Q")
      roh = b"\n".join(o if isinstance(o, bytes) else o.encode("ascii") for o in ops)
      daten_z = zlib.compress(roh)
      inhalt = neu(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(daten_z) + daten_z + b"\nendstream")
      kinder.append(neu(("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %s %s] /Resources << /Font << /F1 %d 0 R "
                         "/F2 %d 0 R >> >> /Contents %d 0 R >>" % (seiten_obj, _f(W), _f(H), f1, f2, inhalt)).encode()))
   objekte[katalog - 1] = ("<< /Type /Catalog /Pages %d 0 R >>" % seiten_obj).encode()
   objekte[seiten_obj - 1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (
      " ".join("%d 0 R" % k for k in kinder), len(kinder))).encode()
   info = neu(("<< /Producer (Mathias Akku-Werkzeug) /Title (Akku-Etiketten) /CreationDate (D:%s) >>"
               % time.strftime("%Y%m%d%H%M%S")).encode())
   aus = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
   lagen = []
   for i, o in enumerate(objekte, 1):
      lagen.append(len(aus))
      aus += b"%d 0 obj\n" % i + o + b"\nendobj\n"
   xref = len(aus)
   aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objekte) + 1)
   for l in lagen:
      aus += b"%010d 00000 n \n" % l
   aus += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
      len(objekte) + 1, katalog, info, xref)
   return bytes(aus), len(seiten), ppd


def pdf(nummern, ziel, cfg, start=0, kopien=1, rahmen=False, daten=None):
   """Wie etiketten_bauform.pdf, aber ohne Qt; ziel = Pfad. Liefert (ziel, seiten). / like the Qt version."""
   roh, n, _ = pdf_bytes(nummern, cfg, start, kopien, rahmen, daten)
   with open(ziel, "wb") as f:
      f.write(roh)
   return ziel, n
