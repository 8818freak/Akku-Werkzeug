# -*- coding: utf-8 -*-
# Mac-App 0.4.1: kleiner DataMatrix-Erzeuger (ECC 200, ISO/IEC 16022), ganz ohne fremde Bibliotheken und ohne Netz.
# Für sehr kleine Etiketten (AAA, AAAA): bei gleichem Inhalt braucht DataMatrix deutlich weniger Module als ein
# QR-Code und nur 1 Modul Ruhezone statt 4.
# Mac app 0.4.1: tiny DataMatrix encoder (ECC 200, ISO/IEC 16022), no third-party libraries, no network.
# For very small labels: for the same content DataMatrix needs far fewer modules than QR and only a 1-module quiet zone.
#
# Umfang: ASCII-Kodierung (Ziffernpaare zusammengefaßt, Zeichen > 127 über Upper Shift), quadratische Symbole
# 10×10 bis 48×48 (ein Reed-Solomon-Block). Für Akkukennungen reicht das weit.
# Scope: ASCII encoding, square symbols 10×10 … 48×48 (single RS block); plenty for battery identifiers.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

# (Symbolgröße, Datenbereich je Region, Regionen je Richtung, Datenwörter, Fehlerkorrekturwörter)
# (symbol size, data region size, regions per direction, data codewords, error correction codewords)
GROESSEN = [
   (10, 8, 1, 3, 5), (12, 10, 1, 5, 7), (14, 12, 1, 8, 10), (16, 14, 1, 12, 12), (18, 16, 1, 18, 14),
   (20, 18, 1, 22, 18), (22, 20, 1, 30, 20), (24, 22, 1, 36, 24), (26, 24, 1, 44, 28),
   (32, 14, 2, 62, 36), (36, 16, 2, 86, 42), (40, 18, 2, 114, 48), (44, 20, 2, 144, 56), (48, 22, 2, 174, 68),
]
RUHEZONE = 1           # Module / modules

# ---------------------------------------------------------------- Galois-Feld GF(256), Polynom 0x12D / field, poly 0x12D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
   _EXP[_i] = _x
   _LOG[_x] = _i
   _x <<= 1
   if _x & 0x100:
      _x ^= 0x12D
for _i in range(255, 512):
   _EXP[_i] = _EXP[_i - 255]


def _mul(a, b):
   """Multiplikation im GF(256) über die Log-/Exp-Tafeln. / multiplication in GF(256) via the log/exp tables."""
   if a == 0 or b == 0:
      return 0
   return _EXP[_LOG[a] + _LOG[b]]


def _generator(n):
   """Generatorpolynom (x − α¹)…(x − αⁿ), Koeffizienten vom höchsten Grad an.
   generator polynomial, coefficients from the highest degree."""
   g = [1]
   for i in range(1, n + 1):
      neu = [0] * (len(g) + 1)
      for j, c in enumerate(g):
         neu[j] ^= c
         neu[j + 1] ^= _mul(c, _EXP[i])
      g = neu
   return g


def fehlerkorrektur(daten, n):
   """n Reed-Solomon-Prüfwörter zu den Datenwörtern / n Reed-Solomon check words for the data words."""
   g = _generator(n)
   rest = [0] * n
   for d in daten:
      f = d ^ rest[0]
      rest = rest[1:] + [0]
      if f:
         for j in range(n):
            rest[j] ^= _mul(g[j + 1], f)
   return rest


# ---------------------------------------------------------------- Kodierung / encoding
def ascii_kodieren(text):
   """Text → Datenwörter im ASCII-Modus (Ziffernpaare 130–229, Zeichen + 1, Latin-1 > 127 über 235).
   text → data codewords in ASCII mode."""
   b = text.encode("latin-1") if isinstance(text, str) else bytes(text)
   aus, i = [], 0
   while i < len(b):
      c = b[i]
      if 48 <= c <= 57 and i + 1 < len(b) and 48 <= b[i + 1] <= 57:
         aus.append(130 + (c - 48) * 10 + (b[i + 1] - 48))
         i += 2
         continue
      if c > 127:
         aus += [235, c - 127]
      else:
         aus.append(c + 1)
      i += 1
   return aus


def _auffuellen(cw, kapazitaet):
   """Füllwörter: erstes 129, danach mit dem 253-Zustand-Verfahren verwürfelt.
   pad codewords: first 129, then randomised with the 253-state algorithm."""
   cw = list(cw)
   if len(cw) < kapazitaet:
      cw.append(129)
   while len(cw) < kapazitaet:
      pos = len(cw) + 1
      w = 129 + ((149 * pos) % 253) + 1
      if w > 254:
         w -= 254
      cw.append(w)
   return cw


# ---------------------------------------------------------------- Plazierung (ISO/IEC 16022 Anhang F) / placement
def _plazieren(nrow, ncol, cw):
   """Verteilt die Codewörter nach ISO/IEC 16022 Anhang F auf das Modulfeld (−1 = noch frei).
   places the codewords onto the module grid per ISO/IEC 16022 annex F (−1 = still free)."""
   feld = [[-1] * ncol for _ in range(nrow)]

   def modul(r, c, nr, bit):
      """Setzt ein Bit eines Codeworts; negative Koordinaten werden um den Rand gewickelt.
      sets one bit of a codeword; negative coordinates wrap around the edge."""
      if r < 0:
         r += nrow
         c += 4 - ((nrow + 4) % 8)
      if c < 0:
         c += ncol
         r += 4 - ((ncol + 4) % 8)
      feld[r][c] = (cw[nr - 1] >> (8 - bit)) & 1

   def utah(r, c, nr):
      modul(r - 2, c - 2, nr, 1); modul(r - 2, c - 1, nr, 2); modul(r - 1, c - 2, nr, 3); modul(r - 1, c - 1, nr, 4)
      modul(r - 1, c, nr, 5); modul(r, c - 2, nr, 6); modul(r, c - 1, nr, 7); modul(r, c, nr, 8)

   def ecke(nr, punkte):
      for bit, (r, c) in enumerate(punkte, 1):
         modul(r, c, nr, bit)

   nr, r, c = 1, 4, 0
   while True:
      if r == nrow and c == 0:
         ecke(nr, [(nrow - 1, 0), (nrow - 1, 1), (nrow - 1, 2), (0, ncol - 2), (0, ncol - 1), (1, ncol - 1),
                   (2, ncol - 1), (3, ncol - 1)]); nr += 1
      if r == nrow - 2 and c == 0 and ncol % 4:
         ecke(nr, [(nrow - 3, 0), (nrow - 2, 0), (nrow - 1, 0), (0, ncol - 4), (0, ncol - 3), (0, ncol - 2),
                   (0, ncol - 1), (1, ncol - 1)]); nr += 1
      if r == nrow - 2 and c == 0 and ncol % 8 == 4:
         ecke(nr, [(nrow - 3, 0), (nrow - 2, 0), (nrow - 1, 0), (0, ncol - 2), (0, ncol - 1), (1, ncol - 1),
                   (2, ncol - 1), (3, ncol - 1)]); nr += 1
      if r == nrow + 4 and c == 2 and not ncol % 8:
         ecke(nr, [(nrow - 1, 0), (nrow - 1, ncol - 1), (0, ncol - 3), (0, ncol - 2), (0, ncol - 1), (1, ncol - 3),
                   (1, ncol - 2), (1, ncol - 1)]); nr += 1
      while True:                    # schräg nach oben / diagonally up
         if r < nrow and c >= 0 and feld[r][c] == -1:
            utah(r, c, nr); nr += 1
         r -= 2; c += 2
         if not (r >= 0 and c < ncol):
            break
      r += 1; c += 3
      while True:                    # schräg nach unten / diagonally down
         if r >= 0 and c < ncol and feld[r][c] == -1:
            utah(r, c, nr); nr += 1
         r += 2; c -= 2
         if not (r < nrow and c >= 0):
            break
      r += 3; c += 1
      if not (r < nrow or c < ncol):
         break
   if feld[nrow - 1][ncol - 1] == -1:   # festes Eckmuster / fixed corner pattern
      feld[nrow - 1][ncol - 1] = feld[nrow - 2][ncol - 2] = 1
      feld[nrow - 1][ncol - 2] = feld[nrow - 2][ncol - 1] = 0
   for zeile in feld:
      for j, v in enumerate(zeile):
         if v == -1:
            zeile[j] = 0
   return feld


def matrix(text, mindestgroesse=10):
   """DataMatrix-Symbol für text als Liste von Zeilen (True = dunkel), ohne Ruhezone; kleinstes passendes Symbol.
   DataMatrix symbol for text as list of rows (True = dark), without quiet zone; smallest fitting symbol."""
   daten = ascii_kodieren(text)
   for groesse, region, anzahl, n_daten, n_ecc in GROESSEN:
      if groesse < mindestgroesse or len(daten) > n_daten:
         continue
      cw = _auffuellen(daten, n_daten)
      cw += fehlerkorrektur(cw, n_ecc)
      n = region * anzahl
      inhalt = _plazieren(n, n, cw)
      sym = [[False] * groesse for _ in range(groesse)]
      schritt = region + 2
      for rr in range(anzahl):
         for rc in range(anzahl):
            y0, x0 = rr * schritt, rc * schritt
            for y in range(schritt):
               for x in range(schritt):
                  if x == 0 or y == schritt - 1:          # durchgezogenes L / solid L
                     v = True
                  elif y == 0:                            # Taktspur oben / clock track top
                     v = x % 2 == 0
                  elif x == schritt - 1:                  # Taktspur rechts / clock track right
                     v = y % 2 == 1
                  else:
                     v = bool(inhalt[rr * region + y - 1][rc * region + x - 1])
                  sym[y0 + y][x0 + x] = v
      return sym
   from . import texte as _T   # Mac-App 0.9.3.1: Text aus dem Katalog / text from the catalogue
   raise ValueError(_T.KText("c_datamatrix_mini.zu_lang"))
