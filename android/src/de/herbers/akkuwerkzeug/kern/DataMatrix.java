// Mathias Akku-Werkzeug – Android-App
// Eigener DataMatrix-Dekoder (ECC 200, ISO/IEC 16022) ohne Fremdbibliotheken: Modulraster → Text.
// Gegenstück zu datamatrix_mini.py des Desktop-Programms (gleiche Tabellen, gleiche Plazierung, umgekehrt).
// Umfang: quadratische Symbole 10×10 bis 48×48 (ein Reed-Solomon-Block), Reed-Solomon-Fehlerkorrektur
// (Berlekamp-Massey, Chien, Forney), Kodierungen ASCII, C40, Text, X12, EDIFACT, Base 256.
// Own DataMatrix decoder (ECC 200) without third-party libraries: module grid → text. Counterpart of the desktop
// encoder datamatrix_mini.py. Square symbols 10×10 … 48×48 (single RS block), full RS error correction,
// encodations ASCII, C40, Text, X12, EDIFACT, Base 256.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

public final class DataMatrix {
   private DataMatrix() {}

   /** (Symbolgröße, Datenbereich je Region, Regionen je Richtung, Datenwörter, Prüfwörter) – wie datamatrix_mini.
    *  (symbol size, data region size, regions per direction, data codewords, check codewords). */
   public static final int[][] GROESSEN = {
      {10, 8, 1, 3, 5}, {12, 10, 1, 5, 7}, {14, 12, 1, 8, 10}, {16, 14, 1, 12, 12}, {18, 16, 1, 18, 14},
      {20, 18, 1, 22, 18}, {22, 20, 1, 30, 20}, {24, 22, 1, 36, 24}, {26, 24, 1, 44, 28},
      {32, 14, 2, 62, 36}, {36, 16, 2, 86, 42}, {40, 18, 2, 114, 48}, {44, 20, 2, 144, 56}, {48, 22, 2, 174, 68},
   };

   // ---------------------------------------------------------------- Galois-Feld GF(256), Polynom 0x12D / field
   static final int[] EXP = new int[512];
   static final int[] LOG = new int[256];
   static {
      int x = 1;
      for (int i = 0; i < 255; i++) {
         EXP[i] = x;
         LOG[x] = i;
         x <<= 1;
         if ((x & 0x100) != 0) x ^= 0x12D;
      }
      for (int i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
   }

   static int mul(int a, int b) { return (a == 0 || b == 0) ? 0 : EXP[LOG[a] + LOG[b]]; }
   static int div(int a, int b) { return a == 0 ? 0 : EXP[(LOG[a] + 255 - LOG[b]) % 255]; }

   /** Eintrag der Größentabelle zu einer Symbolgröße oder null. / table row for a symbol size or null. */
   public static int[] groesse(int n) {
      for (int[] g : GROESSEN) if (g[0] == n) return g;
      return null;
   }

   /** Muster-Soll für Rand/Taktspur einer Region: true = dunkel, null = Datenmodul.
    *  expected finder/clock module (true = dark) or null for a data module. */
   public static Boolean muster(int n, int y, int x) {
      int[] g = groesse(n);
      int schritt = g[1] + 2;
      int yy = y % schritt, xx = x % schritt;
      if (xx == 0 || yy == schritt - 1) return Boolean.TRUE;
      if (yy == 0) return xx % 2 == 0;
      if (xx == schritt - 1) return yy % 2 == 1;
      return null;
   }

   // ---------------------------------------------------------------- Reed-Solomon
   /** Korrigiert cw (Daten + Prüfwörter) an Ort und Stelle; false = nicht korrigierbar.
    *  corrects cw in place; false = uncorrectable. */
   static boolean rsKorrigieren(int[] cw, int nEcc) {
      int len = cw.length;
      int[] s = new int[nEcc + 1];              // s[1..nEcc]
      boolean fehler = false;
      for (int j = 1; j <= nEcc; j++) {
         int a = EXP[j % 255], v = 0;
         for (int c : cw) v = mul(v, a) ^ c;
         s[j] = v;
         if (v != 0) fehler = true;
      }
      if (!fehler) return true;
      // Berlekamp-Massey → Fehlerortungspolynom C (aufsteigend) / error locator (ascending)
      int[] c = new int[nEcc + 2], b = new int[nEcc + 2];
      c[0] = 1; b[0] = 1;
      int l = 0, m = 1, bb = 1;
      for (int n = 0; n < nEcc; n++) {
         int d = s[n + 1];
         for (int i = 1; i <= l; i++) d ^= mul(c[i], s[n + 1 - i]);
         if (d == 0) { m++; continue; }
         int[] t = c.clone();
         int f = div(d, bb);
         for (int i = 0; i + m < c.length; i++) c[i + m] ^= mul(f, b[i]);
         if (2 * l <= n) { l = n + 1 - l; b = t; bb = d; m = 1; } else m++;
      }
      if (2 * l > nEcc) return false;
      // Chien-Suche / Chien search
      int[] orte = new int[l];
      int gefunden = 0;
      for (int i = 0; i < len; i++) {
         int p = len - 1 - i;                    // Potenz von x / power of x
         int xinv = EXP[(255 - p % 255) % 255];
         int v = 0, xp = 1;
         for (int k = 0; k <= l; k++) { v ^= mul(c[k], xp); xp = mul(xp, xinv); }
         if (v == 0) {
            if (gefunden == l) return false;
            orte[gefunden++] = i;
         }
      }
      if (gefunden != l) return false;
      // Omega = S(x)·Lambda(x) mod x^nEcc
      int[] om = new int[nEcc];
      for (int i = 0; i < nEcc; i++) {
         int v = 0;
         for (int k = 0; k <= Math.min(i, l); k++) v ^= mul(c[k], s[i - k + 1]);
         om[i] = v;
      }
      // Forney (erste Nullstelle alpha^1) / Forney (first root alpha^1)
      for (int o : orte) {
         int p = len - 1 - o;
         int xinv = EXP[(255 - p % 255) % 255];
         int zaehler = 0, xp = 1;
         for (int i = 0; i < nEcc; i++) { zaehler ^= mul(om[i], xp); xp = mul(xp, xinv); }
         int nenner = 0;
         xp = 1;                                  // Ableitung: ungerade Glieder / derivative: odd terms
         for (int k = 1; k <= l; k += 2) {
            nenner ^= mul(c[k], xp);
            xp = mul(xp, mul(xinv, xinv));
         }
         if (nenner == 0) return false;
         cw[o] ^= div(zaehler, nenner);
      }
      for (int j = 1; j <= nEcc; j++) {             // Gegenprobe / verify
         int a = EXP[j % 255], v = 0;
         for (int x : cw) v = mul(v, a) ^ x;
         if (v != 0) return false;
      }
      return true;
   }

   /** Für Tests: Prüfwörter berechnen (wie fehlerkorrektur() in datamatrix_mini). / for tests: compute check words. */
   static int[] rsPruefwoerter(int[] daten, int n) {
      int[] g = {1};
      for (int i = 1; i <= n; i++) {
         int[] neu = new int[g.length + 1];
         for (int j = 0; j < g.length; j++) { neu[j] ^= g[j]; neu[j + 1] ^= mul(g[j], EXP[i]); }
         g = neu;
      }
      int[] rest = new int[n];
      for (int d : daten) {
         int f = d ^ rest[0];
         System.arraycopy(rest, 1, rest, 0, n - 1);
         rest[n - 1] = 0;
         if (f != 0) for (int j = 0; j < n; j++) rest[j] ^= mul(g[j + 1], f);
      }
      return rest;
   }

   // ---------------------------------------------------------------- Plazierung (ISO/IEC 16022 Anhang F) / placement
   /** Liefert für jedes Datenmodul (Zeile, Spalte) den Wert nr*8 + (bit-1), sonst -1.
    *  for each data module the value nr*8 + (bit-1) (nr from 0), else -1. */
   static int[][] plazierung(int nrow, int ncol) {
      int[][] f = new int[nrow][ncol];
      for (int[] z : f) java.util.Arrays.fill(z, -1);
      int nr = 1, r = 4, c = 0;
      while (true) {
         if (r == nrow && c == 0) {
            ecke(f, nrow, ncol, nr++, new int[]{nrow - 1, 0, nrow - 1, 1, nrow - 1, 2, 0, ncol - 2, 0, ncol - 1, 1, ncol - 1, 2, ncol - 1, 3, ncol - 1});
         }
         if (r == nrow - 2 && c == 0 && ncol % 4 != 0) {
            ecke(f, nrow, ncol, nr++, new int[]{nrow - 3, 0, nrow - 2, 0, nrow - 1, 0, 0, ncol - 4, 0, ncol - 3, 0, ncol - 2, 0, ncol - 1, 1, ncol - 1});
         }
         if (r == nrow - 2 && c == 0 && ncol % 8 == 4) {
            ecke(f, nrow, ncol, nr++, new int[]{nrow - 3, 0, nrow - 2, 0, nrow - 1, 0, 0, ncol - 2, 0, ncol - 1, 1, ncol - 1, 2, ncol - 1, 3, ncol - 1});
         }
         if (r == nrow + 4 && c == 2 && ncol % 8 == 0) {
            ecke(f, nrow, ncol, nr++, new int[]{nrow - 1, 0, nrow - 1, ncol - 1, 0, ncol - 3, 0, ncol - 2, 0, ncol - 1, 1, ncol - 3, 1, ncol - 2, 1, ncol - 1});
         }
         do {                                      // schräg nach oben / diagonally up
            if (r < nrow && c >= 0 && f[r][c] == -1) utah(f, nrow, ncol, r, c, nr++);
            r -= 2; c += 2;
         } while (r >= 0 && c < ncol);
         r += 1; c += 3;
         do {                                      // schräg nach unten / diagonally down
            if (r >= 0 && c < ncol && f[r][c] == -1) utah(f, nrow, ncol, r, c, nr++);
            r += 2; c -= 2;
         } while (r < nrow && c >= 0);
         r += 3; c += 1;
         if (!(r < nrow || c < ncol)) break;
      }
      return f;
   }

   /** Merkt im Feld, welches Codewort-Bit an (r, c) liegt; negative Koordinaten werden um den Rand gewickelt.
    *  Records which codeword bit sits at (r, c); negative coordinates wrap around the edge. */
   private static void modul(int[][] f, int nrow, int ncol, int r, int c, int nr, int bit) {
      if (r < 0) { r += nrow; c += 4 - ((nrow + 4) % 8); }
      if (c < 0) { c += ncol; r += 4 - ((ncol + 4) % 8); }
      f[r][c] = (nr - 1) * 8 + (bit - 1);
   }

   /** Die übliche „Utah“-Form eines Codeworts (8 Module) nach ISO/IEC 16022 Anhang F.
    *  The regular "Utah" shape of one codeword (8 modules) per ISO/IEC 16022 annex F. */
   private static void utah(int[][] f, int nrow, int ncol, int r, int c, int nr) {
      modul(f, nrow, ncol, r - 2, c - 2, nr, 1); modul(f, nrow, ncol, r - 2, c - 1, nr, 2);
      modul(f, nrow, ncol, r - 1, c - 2, nr, 3); modul(f, nrow, ncol, r - 1, c - 1, nr, 4);
      modul(f, nrow, ncol, r - 1, c, nr, 5); modul(f, nrow, ncol, r, c - 2, nr, 6);
      modul(f, nrow, ncol, r, c - 1, nr, 7); modul(f, nrow, ncol, r, c, nr, 8);
   }

   private static void ecke(int[][] f, int nrow, int ncol, int nr, int[] p) {
      for (int k = 0; k < 8; k++) modul(f, nrow, ncol, p[2 * k], p[2 * k + 1], nr, k + 1);
   }

   // ---------------------------------------------------------------- Symbol → Text / symbol → text
   /** Modulraster (true = dunkel, ohne Ruhezone) → Text oder null. / module grid → text or null. */
   public static String dekodieren(boolean[][] sym) {
      int n = sym.length;
      int[] g = groesse(n);
      if (g == null) return null;
      int region = g[1], anzahl = g[2], nDaten = g[3], nEcc = g[4];
      int innen = region * anzahl, schritt = region + 2;
      boolean[][] daten = new boolean[innen][innen];
      for (int rr = 0; rr < anzahl; rr++)
         for (int rc = 0; rc < anzahl; rc++)
            for (int y = 1; y <= region; y++)
               for (int x = 1; x <= region; x++)
                  daten[rr * region + y - 1][rc * region + x - 1] = sym[rr * schritt + y][rc * schritt + x];
      int[][] p = plazierung(innen, innen);
      int[] cw = new int[nDaten + nEcc];
      for (int y = 0; y < innen; y++)
         for (int x = 0; x < innen; x++) {
            int v = p[y][x];
            if (v < 0 || !daten[y][x]) continue;
            int nr = v >> 3, bit = (v & 7) + 1;
            if (nr < cw.length) cw[nr] |= 1 << (8 - bit);
         }
      if (!rsKorrigieren(cw, nEcc)) return null;
      int[] d = new int[nDaten];
      System.arraycopy(cw, 0, d, 0, nDaten);
      return datenwoerter(d);
   }

   private static final String C40_SHIFT2 = "!\"#$%&'()*+,-./:;<=>?@[\\]^_";

   /** Datenwörter → Text; null bei unbekannter Kodierung. / data codewords → text; null if unsupported. */
   static String datenwoerter(int[] d) {
      StringBuilder b = new StringBuilder();
      int i = 0;
      boolean obenAscii = false;
      while (i < d.length) {
         int v = d[i++];
         if (v == 0) return null;
         if (v <= 128) {
            b.append((char) (v - 1 + (obenAscii ? 128 : 0)));
            obenAscii = false;
         } else if (v == 129) {
            break;                                     // Füllwort = Ende / pad = end
         } else if (v <= 229) {
            int z = v - 130;
            b.append((char) ('0' + z / 10)).append((char) ('0' + z % 10));
         } else if (v == 230 || v == 239) {
            i = c40Text(d, i, b, v == 239);
            if (i < 0) return null;
         } else if (v == 238) {
            i = x12(d, i, b);
         } else if (v == 240) {
            i = edifact(d, i, b);
         } else if (v == 231) {
            i = base256(d, i, b);
            if (i < 0) return null;
         } else if (v == 232) {
            b.append((char) 29);                       // FNC1 → GS
         } else if (v == 235) {
            obenAscii = true;
         } else if (v == 236) {
            b.append("[)>\u001E05\u001D");
         } else if (v == 237) {
            b.append("[)>\u001E06\u001D");
         } else if (v == 241) {
            i++;                                       // ECI überspringen / skip ECI
         } else {
            return null;                               // 233, 234: nicht unterstützt / unsupported
         }
      }
      return b.toString();
   }

   /** Dekodiert C40- bzw. Text-Modus (je 2 Codewörter = 3 Zeichen, mit Shift-Sätzen); liefert die nächste Position.
    *  Decodes C40 or Text mode (2 codewords = 3 characters, with shift sets); returns the next position. */
   private static int c40Text(int[] d, int i, StringBuilder b, boolean text) {
      int shift = 0;
      boolean oben = false;
      while (i + 1 < d.length) {
         if (d[i] == 254) return i + 1;               // zurück zu ASCII / unlatch
         int v = d[i] * 256 + d[i + 1] - 1;
         i += 2;
         int[] w = {v / 1600, (v / 40) % 40, v % 40};
         for (int c : w) {
            int ch = -1;
            if (shift == 0) {
               if (c < 3) { shift = c + 1; continue; }
               if (c == 3) ch = ' ';
               else if (c < 14) ch = '0' + c - 4;
               else if (c < 40) ch = (text ? 'a' : 'A') + c - 14;
            } else if (shift == 1) {
               ch = c;
               shift = 0;
            } else if (shift == 2) {
               shift = 0;
               if (c < 27) ch = C40_SHIFT2.charAt(c);
               else if (c == 27) ch = 29;
               else if (c == 30) { oben = true; continue; }
               else continue;
            } else {
               shift = 0;
               if (text) ch = c == 0 ? '`' : (c < 27 ? 'A' + c - 1 : "{|}~\u007f".charAt(Math.min(c - 27, 4)));
               else ch = 96 + c;
            }
            if (ch >= 0) {
               b.append((char) (ch + (oben ? 128 : 0)));
               oben = false;
            }
         }
      }
      return i;
   }

   /** Dekodiert den X12-Modus (ANSI X12: CR * &gt; Leerzeichen 0–9 A–Z); 254 schaltet zurück zu ASCII.
    *  Decodes X12 mode (ANSI X12: CR * &gt; space 0–9 A–Z); 254 returns to ASCII. */
   private static int x12(int[] d, int i, StringBuilder b) {
      while (i + 1 < d.length) {
         if (d[i] == 254) return i + 1;
         int v = d[i] * 256 + d[i + 1] - 1;
         i += 2;
         for (int c : new int[]{v / 1600, (v / 40) % 40, v % 40}) {
            if (c == 0) b.append('\r');
            else if (c == 1) b.append('*');
            else if (c == 2) b.append('>');
            else if (c == 3) b.append(' ');
            else if (c < 14) b.append((char) ('0' + c - 4));
            else b.append((char) ('A' + c - 14));
         }
      }
      return i;
   }

   /** Dekodiert den EDIFACT-Modus (3 Bytes = 4 Zeichen zu 6 Bit); Wert 31 schaltet zurück zu ASCII.
    *  Decodes EDIFACT mode (3 bytes = 4 six-bit characters); value 31 returns to ASCII. */
   private static int edifact(int[] d, int i, StringBuilder b) {
      while (i < d.length) {
         int v = 0;
         for (int k = 0; k < 3; k++) v = (v << 8) | (i + k < d.length ? d[i + k] : 0);
         for (int k = 0; k < 4; k++) {
            int c = (v >> (18 - 6 * k)) & 63;
            if (c == 31) return i + new int[]{1, 2, 3, 3}[k];     // zurück zu ASCII / unlatch
            b.append((char) ((c & 32) != 0 ? c : c | 64));
         }
         i += 3;
      }
      return i;
   }

   /** Dekodiert den Base-256-Modus: Längenfeld (0 = bis zum Ende, ab 250 zweistellig), dann Rohbytes; -1 bei Fehler.
    *  Decodes Base 256 mode: length field (0 = to the end, two bytes from 250), then raw bytes; -1 on error. */
   private static int base256(int[] d, int i, StringBuilder b) {
      int pos = i + 1;
      int laenge = ab255(d[i++], pos++);
      if (laenge == 0) laenge = d.length - i;
      else if (laenge >= 250) {
         if (i >= d.length) return -1;
         laenge = 250 * (laenge - 249) + ab255(d[i++], pos++);
      }
      if (i + laenge > d.length) return -1;
      for (int k = 0; k < laenge; k++) b.append((char) ab255(d[i++], pos++));
      return i;
   }

   /** Macht die 255-Zustand-Verwürfelung eines Base-256-Bytes rückgängig (abhängig von der Position).
    *  Undoes the 255-state randomising of a Base 256 byte (depends on the position). */
   private static int ab255(int v, int pos) {
      int r = (149 * pos) % 255 + 1;
      int t = v - r;
      return t >= 0 ? t : t + 256;
   }
}
