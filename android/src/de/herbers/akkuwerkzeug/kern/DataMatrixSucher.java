// Mathias Akku-Werkzeug – Android-App
// Findet ein DataMatrix-Symbol in einem Graustufenbild (Kamera-Vorschau, Y-Ebene) und liest es – ohne ML Kit,
// ohne Google, ohne Fremdbibliotheken.
// Ablauf: Ausschnitt verkleinern → örtliche Schwelle → dunkle Flächen leicht verbreitern → zusammenhängende Flächen
// → konvexe Hülle → mehrere Vierecks-Annahmen (kleinstes umschließendes Rechteck, L-Dreieck, Eckpunkte für
// Schrägsicht) → je Lage/Größe Rand-Muster (L + Taktspur) prüfen → Raster abtasten → Reed-Solomon entscheidet.
// Finds and reads a DataMatrix symbol in a greyscale image (camera preview Y plane) – no ML Kit, no Google, no
// third-party libraries. Pipeline: crop+scale → local threshold → slight dilation → connected components → convex
// hull → several quad hypotheses → finder/clock pattern score per orientation/size → sample grid → RS decides.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class DataMatrixSucher {
   private DataMatrixSucher() {}

   /** Größte Kantenlänge des Arbeitsbildes. / largest side of the working image. */
   static final int ARBEIT = 480;

   /**
    * Sucht im Bild (Y-Werte 0–255, zeilenweise, Zeilenabstand stride) und liefert den Text oder null.
    * Zwei Durchgänge: fast ganzes Bild und die Mitte vergrößert (kleine Etiketten aus Abstand).
    * searches the image and returns the text or null; two passes: most of the frame and the zoomed centre.
    */
   public static String suchen(byte[] y, int breite, int hoehe, int stride) {
      int seite = Math.min(breite, hoehe);
      for (double anteil : new double[]{0.95, 0.5}) {
         int s = (int) (seite * anteil);
         int x0 = (breite - s) / 2, y0 = (hoehe - s) / 2;
         String t = suchenAusschnitt(y, stride, x0, y0, s, s);
         if (t != null) return t;
      }
      return null;
   }

   /** Sucht im Ausschnitt; verkleinert ihn vorher auf höchstens ARBEIT Pixel Kantenlänge (Tempo).
       Searches in the crop; scales it down first to at most ARBEIT pixels per side (speed). */
   static String suchenAusschnitt(byte[] y, int stride, int x0, int y0, int w, int h) {
      int f = Math.max(1, (int) Math.ceil(Math.max(w, h) / (double) ARBEIT));
      int bw = w / f, bh = h / f;
      int[] g = new int[bw * bh];
      for (int yy = 0; yy < bh; yy++)
         for (int xx = 0; xx < bw; xx++) {
            int summe = 0;
            for (int dy = 0; dy < f; dy++) {
               int zeile = (y0 + yy * f + dy) * stride + x0 + xx * f;
               for (int dx = 0; dx < f; dx++) summe += y[zeile + dx] & 255;
            }
            g[yy * bw + xx] = summe / (f * f);
         }
      return suchenGrau(g, bw, bh);
   }

   /** Graubild int[w*h] (0–255) → Text oder null. / grey image → text or null. */
   public static String suchenGrau(int[] g, int w, int h) {
      Bild b = new Bild(g, w, h);
      List<int[]> flaechen = b.flaechen();
      List<double[][]> annahmen = new ArrayList<>();
      for (int[] fl : flaechen) {
         double[][] huelle = huelle(fl, w);
         if (huelle.length < 4) continue;
         double[][] rechteck = kleinstesRechteck(huelle);
         if (rechteck == null) continue;
         annahmen.add(schrumpfen(rechteck, 1.0));
         annahmen.add(schrumpfen(eckpunkte(huelle, rechteck), 1.0));
         double[][] kanten = kantenEcken(huelle, rechteck);
         if (kanten != null) annahmen.add(schrumpfen(kanten, 1.0));
         double[][] l = lDreieck(huelle);
         if (l != null) annahmen.add(schrumpfen(l, 1.0));
      }
      // Je Annahme, Lage und Größe: erst das L prüfen, dann die Ecke oben rechts (gegenüber dem L, bei Schrägsicht und
      // abgeschnittener Hülle unsicher) per Bergsteigen auf beste Taktspur schieben, dann dekodieren.
      // per hypothesis, orientation and size: check the L first, then hill-climb the top-right corner (opposite the
      // L, uncertain with perspective/cut hull) to the best clock track, then decode.
      List<Object[]> kandidaten = new ArrayList<>();     // {punkte, viereck, groesse}
      for (double[][] q : annahmen) {
         if (!quadratisch(q)) continue;                   // Textbalken u. ä. auslassen / skip text bars etc.
         double kante = Math.min(abstand(q[0], q[1]), abstand(q[1], q[2]));
         for (int lage = 0; lage < 8; lage++) {
            double[][] o = ordnen(q, lage);
            // je Lage nur die zwei besten Größen behalten / keep only the two best sizes per orientation
            Object[] erst = null, zweit = null;
            for (int[] gr : DataMatrix.GROESSEN) {
               int n = gr[0];
               if (kante / n < 1.6) break;               // Module zu klein / modules too small
               if (b.lPunkte(o, n) < 0.85) continue;
               double[][] grob = b.eckeGrob(o, n);        // Größe erst nach grober Eckensuche bewerten
               Object[] k = {b.musterPunkte(grob, n), grob, n};   // rate size only after a coarse corner search
               if (erst == null || (Double) k[0] > (Double) erst[0]) { zweit = erst; erst = k; }
               else if (zweit == null || (Double) k[0] > (Double) zweit[0]) zweit = k;
            }
            if (erst != null) kandidaten.add(erst);
            if (zweit != null) kandidaten.add(zweit);
         }
      }
      // erst ohne Verfeinern (schnell), dann die besten verfeinern / first unrefined (fast), then refine the best
      kandidaten.sort((p, q) -> Double.compare((Double) q[0], (Double) p[0]));
      int versuche = 0;
      for (Object[] k : kandidaten) {
         if ((Double) k[0] < 0.80 || versuche++ > 12) break;
         String t = DataMatrix.dekodieren(b.abtasten((double[][]) k[1], (Integer) k[2]));
         if (t != null) return t;
      }
      versuche = 0;
      for (Object[] k : kandidaten) {
         if ((Double) k[0] < 0.55 || versuche++ > 24) break;
         double[][] fein = b.eckeVerfeinern((double[][]) k[1], (Integer) k[2]);
         if (b.musterPunkte(fein, (Integer) k[2]) < 0.80) continue;
         String t = DataMatrix.dekodieren(b.abtasten(fein, (Integer) k[2]));
         if (t != null) return t;
      }
      return null;
   }

   // ------------------------------------------------------------------ Bild / image
   /** Graubild mit Integralbildern für schnelle örtliche Schwellen und dem Hell/Dunkel-Ergebnis.
       Grey image with integral images for fast local thresholds and the dark/light result. */
   static final class Bild {
      final int[] g;
      final int w, h;
      final long[] integral, quadrate;
      final boolean[] dunkel;
      final int radius;

      Bild(int[] g, int w, int h) {
         this.g = g; this.w = w; this.h = h;
         integral = new long[(w + 1) * (h + 1)];
         quadrate = new long[(w + 1) * (h + 1)];
         for (int y = 0; y < h; y++) {
            long zeile = 0, zeileQ = 0;
            for (int x = 0; x < w; x++) {
               int v = g[y * w + x];
               zeile += v;
               zeileQ += (long) v * v;
               integral[(y + 1) * (w + 1) + x + 1] = integral[y * (w + 1) + x + 1] + zeile;
               quadrate[(y + 1) * (w + 1) + x + 1] = quadrate[y * (w + 1) + x + 1] + zeileQ;
            }
         }
         radius = Math.max(4, Math.max(w, h) / 16);
         dunkel = new boolean[w * h];
         for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
               // in ruhigen Flächen (nur Rauschen) gibt es kein Dunkel / no dark in flat (noise-only) areas
               dunkel[y * w + x] = streuung(x, y) >= 14 && istDunkel(g[y * w + x], mittel(x, y));
            }
      }

      /** Standardabweichung im Fenster um (x, y). / standard deviation in the window around (x, y). */
      double streuung(int x, int y) {
         int x1 = Math.max(0, x - radius), x2 = Math.min(w, x + radius + 1);
         int y1 = Math.max(0, y - radius), y2 = Math.min(h, y + radius + 1);
         int ww = w + 1;
         double n = (x2 - x1) * (double) (y2 - y1);
         double s = integral[y2 * ww + x2] - integral[y1 * ww + x2] - integral[y2 * ww + x1] + integral[y1 * ww + x1];
         double q = quadrate[y2 * ww + x2] - quadrate[y1 * ww + x2] - quadrate[y2 * ww + x1] + quadrate[y1 * ww + x1];
         double m = s / n;
         return Math.sqrt(Math.max(0, q / n - m * m));
      }

      double mittel(int x, int y) {
         int x1 = Math.max(0, x - radius), x2 = Math.min(w, x + radius + 1);
         int y1 = Math.max(0, y - radius), y2 = Math.min(h, y + radius + 1);
         long s = integral[y2 * (w + 1) + x2] - integral[y1 * (w + 1) + x2] - integral[y2 * (w + 1) + x1]
               + integral[y1 * (w + 1) + x1];
         return s / (double) ((x2 - x1) * (y2 - y1));
      }

      static boolean istDunkel(double v, double m) {
         return v < m - Math.max(6, m * 0.10);
      }

      /** Zusammenhängende dunkle Flächen (nach 3×3-Verbreiterung) als Pixellisten, größte zuerst.
       *  connected dark areas (after 3×3 dilation) as pixel lists, largest first. */
      List<int[]> flaechen() {
         boolean[] d = new boolean[w * h];
         for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
               if (!dunkel[y * w + x]) continue;
               for (int dy = -1; dy <= 1; dy++)
                  for (int dx = -1; dx <= 1; dx++) {
                     int xx = x + dx, yy = y + dy;
                     if (xx >= 0 && yy >= 0 && xx < w && yy < h) d[yy * w + xx] = true;
                  }
            }
         int[] marke = new int[w * h];
         List<int[]> erg = new ArrayList<>();
         int[] stapel = new int[w * h];
         int min = Math.max(40, (w * h) / 2000), maxSeite = (int) (Math.max(w, h) * 0.98);
         int nr = 0;
         for (int start = 0; start < w * h; start++) {
            if (!d[start] || marke[start] != 0) continue;
            nr++;
            int sp = 0, anzahl = 0;
            stapel[sp++] = start;
            marke[start] = nr;
            int[] liste = new int[256];
            int minx = w, maxx = 0, miny = h, maxy = 0;
            while (sp > 0) {
               int p = stapel[--sp];
               if (anzahl == liste.length) liste = Arrays.copyOf(liste, anzahl * 2);
               liste[anzahl++] = p;
               int x = p % w, y = p / w;
               if (x < minx) minx = x;
               if (x > maxx) maxx = x;
               if (y < miny) miny = y;
               if (y > maxy) maxy = y;
               if (x > 0 && d[p - 1] && marke[p - 1] == 0) { marke[p - 1] = nr; stapel[sp++] = p - 1; }
               if (x < w - 1 && d[p + 1] && marke[p + 1] == 0) { marke[p + 1] = nr; stapel[sp++] = p + 1; }
               if (y > 0 && d[p - w] && marke[p - w] == 0) { marke[p - w] = nr; stapel[sp++] = p - w; }
               if (y < h - 1 && d[p + w] && marke[p + w] == 0) { marke[p + w] = nr; stapel[sp++] = p + w; }
            }
            int bw = maxx - minx + 1, bh = maxy - miny + 1;
            if (anzahl < min || bw < 14 || bh < 14 || bw > maxSeite || bh > maxSeite) continue;
            double verh = bw / (double) bh;
            if (verh < 0.3 || verh > 3.3) continue;
            double fuell = anzahl / (double) (bw * bh);
            if (fuell < 0.2) continue;
            erg.add(Arrays.copyOf(liste, anzahl));
         }
         erg.sort((a, b) -> b.length - a.length);
         return erg.size() > 8 ? erg.subList(0, 8) : erg;
      }

      boolean dunkelBei(double x, double y) {
         int xi = (int) Math.floor(x - 0.5), yi = (int) Math.floor(y - 0.5);
         if (xi < 0 || yi < 0 || xi >= w - 1 || yi >= h - 1) return false;
         double fx = x - 0.5 - xi, fy = y - 0.5 - yi;
         double v = g[yi * w + xi] * (1 - fx) * (1 - fy) + g[yi * w + xi + 1] * fx * (1 - fy)
               + g[(yi + 1) * w + xi] * (1 - fx) * fy + g[(yi + 1) * w + xi + 1] * fx * fy;
         return istDunkel(v, mittel(xi, yi));
      }

      /** Anteil der Rand-/Taktmodule, die zum Soll passen. / share of border modules matching. */
      double musterPunkte(double[][] q, int n) {
         double[] hm = homographie(q);
         int gut = 0, alle = 0;
         for (int i = 0; i < n; i++) {
            int[][] punkte = {{i, 0}, {i, n - 1}, {0, i}, {n - 1, i}};
            for (int[] p : punkte) {
               Boolean soll = DataMatrix.muster(n, p[0], p[1]);
               if (soll == null) continue;
               double[] xy = abbilden(hm, (p[1] + 0.5) / n, (p[0] + 0.5) / n);
               if (dunkelBei(xy[0], xy[1]) == soll) gut++;
               alle++;
            }
         }
         return alle == 0 ? 0 : gut / (double) alle;
      }

      /** Anteil dunkler Module auf dem L (linke Spalte, unterste Zeile). / share of dark modules on the L. */
      double lPunkte(double[][] q, int n) {
         double[] hm = homographie(q);
         int gut = 0;
         for (int i = 0; i < n; i++) {
            double[] a = abbilden(hm, 0.5 / n, (i + 0.5) / n), c = abbilden(hm, (i + 0.5) / n, (n - 0.5) / n);
            if (dunkelBei(a[0], a[1])) gut++;
            if (dunkelBei(c[0], c[1])) gut++;
         }
         return gut / (2.0 * n);
      }

      /** Stetiges Maß für Bergsteigen: Kontrast der Rand-/Taktmodule in Soll-Richtung.
       *  continuous score for hill climbing: contrast of border modules in the expected direction. */
      double musterWert(double[][] q, int n) {
         double[] hm = homographie(q);
         double summe = 0;
         for (int i = 0; i < n; i++) {
            int[][] punkte = {{i, 0}, {i, n - 1}, {0, i}, {n - 1, i}};
            for (int[] p : punkte) {
               Boolean soll = DataMatrix.muster(n, p[0], p[1]);
               if (soll == null) continue;
               double[] xy = abbilden(hm, (p[1] + 0.5) / n, (p[0] + 0.5) / n);
               double d = kontrast(xy[0], xy[1]);
               summe += Math.max(-1, Math.min(1, soll ? d : -d));
            }
         }
         return summe;
      }

      /** (Mittel − Wert) / Streuung, gekappt; positiv = dunkel. / (mean − value) / spread; positive = dark. */
      double kontrast(double x, double y) {
         int xi = (int) Math.floor(x - 0.5), yi = (int) Math.floor(y - 0.5);
         if (xi < 0 || yi < 0 || xi >= w - 1 || yi >= h - 1) return -1;
         double fx = x - 0.5 - xi, fy = y - 0.5 - yi;
         double v = g[yi * w + xi] * (1 - fx) * (1 - fy) + g[yi * w + xi + 1] * fx * (1 - fy)
               + g[(yi + 1) * w + xi] * (1 - fx) * fy + g[(yi + 1) * w + xi + 1] * fx * fy;
         return (mittel(xi, yi) - v) / Math.max(10, streuung(xi, yi));
      }

      /** Ecke oben rechts grob (±3 Module, Schritt 1 Modul) auf beste Musterpunkte setzen.
       *  coarse top-right corner search (±3 modules, step 1 module) for the best pattern score. */
      double[][] eckeGrob(double[][] q, int n) {
         double[][] o = {q[0], q[1], q[2], q[3]};
         double modul = abstand(q[0], q[1]) / n;
         double[] start = q[1], beste = q[1];
         double best = -1;
         for (int iy = -3; iy <= 3; iy++)
            for (int ix = -3; ix <= 3; ix++) {
               o[1] = new double[]{start[0] + ix * modul, start[1] + iy * modul};
               double s = musterPunkte(o, n);
               if (s > best) { best = s; beste = o[1]; }
            }
         o[1] = beste;
         return o;
      }

      /** Ecken nacheinander verschieben (zuerst oben rechts, gegenüber dem L), solange der Kontrast steigt.
       *  move the corners one after another (top right first, opposite the L) while the contrast rises. */
      double[][] eckeVerfeinern(double[][] q, int n) {
         double[][] o = {q[0].clone(), q[1].clone(), q[2].clone(), q[3].clone()};
         double modul = abstand(q[0], q[1]) / n;
         // grob: Ecke oben rechts im Raster ±3 Module absuchen / coarse: grid search top-right corner ±3 modules
         double[] start = o[1].clone(), bestePos = start;
         double best = -1e18;
         for (int iy = -6; iy <= 6; iy++)
            for (int ix = -6; ix <= 6; ix++) {
               o[1] = new double[]{start[0] + ix * modul * 0.5, start[1] + iy * modul * 0.5};
               double s = musterWert(o, n);
               if (s > best) { best = s; bestePos = o[1]; }
            }
         o[1] = bestePos;
         for (int durchgang = 0; durchgang < 2; durchgang++)
            for (int k : new int[]{1, 0, 2, 3, 1}) {
               double schritt = (k == 1 ? 1.0 : 0.5) * modul;
               int runden = 0;
               while (schritt > 0.3 && runden++ < 40) {
                  boolean besser = false;
                  for (int dy = -1; dy <= 1; dy++)
                     for (int dx = -1; dx <= 1; dx++) {
                        if (dx == 0 && dy == 0) continue;
                        double[] alt = o[k];
                        o[k] = new double[]{alt[0] + dx * schritt, alt[1] + dy * schritt};
                        double s = musterWert(o, n);
                        if (s > best + 1e-9) { best = s; besser = true; } else o[k] = alt;
                     }
                  if (!besser) schritt /= 2;
               }
            }
         return o;
      }

      boolean[][] abtasten(double[][] q, int n) {
         double[] hm = homographie(q);
         boolean[][] s = new boolean[n][n];
         for (int r = 0; r < n; r++)
            for (int c = 0; c < n; c++) {
               double[] xy = abbilden(hm, (c + 0.5) / n, (r + 0.5) / n);
               s[r][c] = dunkelBei(xy[0], xy[1]);
            }
         return s;
      }
   }

   // ------------------------------------------------------------------ Geometrie / geometry
   /** Konvexe Hülle (Andrew) aus den Zeilenenden der Fläche. / convex hull from the row ends of the area. */
   static double[][] huelle(int[] fl, int w) {
      java.util.HashMap<Integer, int[]> zeilen = new java.util.HashMap<>();
      for (int p : fl) {
         int x = p % w, y = p / w;
         int[] z = zeilen.get(y);
         if (z == null) zeilen.put(y, new int[]{x, x});
         else { if (x < z[0]) z[0] = x; if (x > z[1]) z[1] = x; }
      }
      List<double[]> pk = new ArrayList<>();
      for (java.util.Map.Entry<Integer, int[]> e : zeilen.entrySet()) {
         int y = e.getKey();
         int[] z = e.getValue();
         pk.add(new double[]{z[0], y}); pk.add(new double[]{z[0], y + 1});
         pk.add(new double[]{z[1] + 1, y}); pk.add(new double[]{z[1] + 1, y + 1});
      }
      pk.sort((a, b) -> a[0] != b[0] ? Double.compare(a[0], b[0]) : Double.compare(a[1], b[1]));
      int n = pk.size();
      double[][] h = new double[2 * n][];
      int k = 0;
      for (int i = 0; i < n; i++) {
         while (k >= 2 && kreuz(h[k - 2], h[k - 1], pk.get(i)) <= 0) k--;
         h[k++] = pk.get(i);
      }
      for (int i = n - 2, t = k + 1; i >= 0; i--) {
         while (k >= t && kreuz(h[k - 2], h[k - 1], pk.get(i)) <= 0) k--;
         h[k++] = pk.get(i);
      }
      return Arrays.copyOf(h, Math.max(0, k - 1));
   }

   /** Viereck ungefähr quadratisch (Seiten 1:1,5, Winkel 90° ± 30°)?
       Is the quad roughly square (sides 1:1.5, angles 90° ± 30°)? */
   static boolean quadratisch(double[][] q) {
      double min = 1e18, max = 0;
      for (int k = 0; k < 4; k++) {
         double l = abstand(q[k], q[(k + 1) % 4]);
         min = Math.min(min, l);
         max = Math.max(max, l);
         double[] a = q[(k + 3) % 4], b = q[k], c = q[(k + 1) % 4];
         double ux = a[0] - b[0], uy = a[1] - b[1], vx = c[0] - b[0], vy = c[1] - b[1];
         double cos = (ux * vx + uy * vy) / Math.max(1e-9, Math.hypot(ux, uy) * Math.hypot(vx, vy));
         if (Math.abs(cos) > 0.5) return false;
      }
      return min > 0 && max / min <= 1.5;
   }

   static double kreuz(double[] o, double[] a, double[] b) {
      return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
   }

   static double abstand(double[] a, double[] b) { return Math.hypot(a[0] - b[0], a[1] - b[1]); }

   /** Kleinstes umschließendes Rechteck (Kanten der Hülle durchprobieren).
       Minimum-area bounding rectangle (tries each edge of the hull). */
   static double[][] kleinstesRechteck(double[][] h) {
      double besteFl = Double.MAX_VALUE;
      double[][] best = null;
      for (int i = 0; i < h.length; i++) {
         double[] a = h[i], b = h[(i + 1) % h.length];
         double l = abstand(a, b);
         if (l < 1e-9) continue;
         double ux = (b[0] - a[0]) / l, uy = (b[1] - a[1]) / l;
         double minU = 1e18, maxU = -1e18, minV = 1e18, maxV = -1e18;
         for (double[] p : h) {
            double u = p[0] * ux + p[1] * uy, v = -p[0] * uy + p[1] * ux;
            minU = Math.min(minU, u); maxU = Math.max(maxU, u);
            minV = Math.min(minV, v); maxV = Math.max(maxV, v);
         }
         double fl = (maxU - minU) * (maxV - minV);
         if (fl < besteFl) {
            besteFl = fl;
            best = new double[][]{zurueck(minU, minV, ux, uy), zurueck(maxU, minV, ux, uy),
                                  zurueck(maxU, maxV, ux, uy), zurueck(minU, maxV, ux, uy)};
         }
      }
      return best;
   }

   private static double[] zurueck(double u, double v, double ux, double uy) {
      return new double[]{u * ux - v * uy, u * uy + v * ux};
   }

   /** Für Schrägsicht: je Rechteckecke der Hüllpunkt, der in Richtung dieser Ecke am weitesten außen liegt.
    *  for perspective: per rectangle corner the hull point farthest out in that corner's direction. */
   static double[][] eckpunkte(double[][] h, double[][] r) {
      double cx = (r[0][0] + r[2][0]) / 2, cy = (r[0][1] + r[2][1]) / 2;
      double[][] e = new double[4][];
      for (int k = 0; k < 4; k++) {
         double dx = r[k][0] - cx, dy = r[k][1] - cy;
         double best = -1e18;
         for (double[] p : h) {
            double s = (p[0] - cx) * dx + (p[1] - cy) * dy;
            if (s > best) { best = s; e[k] = p; }
         }
      }
      return e;
   }

   /** Schrägsicht: Hüllkanten nach den vier Rechteckseiten ordnen, je Seite eine Gerade (längengewichtet) legen und
    *  benachbarte Geraden schneiden. Die abgeschnittene Ecke oben rechts (helles Eckmodul) fällt dabei heraus.
    *  perspective: assign hull edges to the four rectangle sides, fit one line per side (length weighted) and
    *  intersect neighbouring lines; the cut top-right corner (light corner module) drops out. */
   static double[][] kantenEcken(double[][] h, double[][] r) {
      double cx = (r[0][0] + r[2][0]) / 2, cy = (r[0][1] + r[2][1]) / 2;
      double[][] linie = new double[4][];          // Punkt + Richtung / point + direction
      for (int k = 0; k < 4; k++) {
         double[] a = r[k], b = r[(k + 1) % 4];
         double mx = (a[0] + b[0]) / 2 - cx, my = (a[1] + b[1]) / 2 - cy, ml = Math.hypot(mx, my);
         if (ml < 1e-9) return null;
         double nx = mx / ml, ny = my / ml;        // Außennormale der Seite / outward normal
         double sx = 0, sy = 0, sl = 0, dx = 0, dy = 0;
         for (int i = 0; i < h.length; i++) {
            double[] p = h[i], q = h[(i + 1) % h.length];
            double ex = q[0] - p[0], ey = q[1] - p[1], el = Math.hypot(ex, ey);
            if (el < 1e-9) continue;
            double enx = ey / el, eny = -ex / el;    // eine der beiden Normalen / one of the two normals
            double c = enx * nx + eny * ny;
            if (Math.abs(c) < Math.cos(Math.toRadians(20))) continue;
            if (((p[0] + q[0]) / 2 - cx) * nx + ((p[1] + q[1]) / 2 - cy) * ny <= 0) continue;   // andere Seite / other side
            sx += (p[0] + q[0]) / 2 * el; sy += (p[1] + q[1]) / 2 * el; sl += el;
            double vx = ex / el, vy = ey / el;
            if (vx * (-ny) + vy * nx < 0) { vx = -vx; vy = -vy; }
            dx += vx * el; dy += vy * el;
         }
         if (sl < 3) return null;
         double dl = Math.hypot(dx, dy);
         linie[k] = new double[]{sx / sl, sy / sl, dx / dl, dy / dl};
      }
      double[][] e = new double[4][];
      for (int k = 0; k < 4; k++) {
         double[] a = linie[(k + 3) % 4], b = linie[k];
         double den = a[2] * b[3] - a[3] * b[2];
         if (Math.abs(den) < 1e-6) return null;
         double t = ((b[0] - a[0]) * b[3] - (b[1] - a[1]) * b[2]) / den;
         e[k] = new double[]{a[0] + a[2] * t, a[1] + a[3] * t};
         if (abstand(e[k], r[k]) > abstand(r[0], r[2]) * 0.3) return null;
      }
      return e;
   }

   /** Nur das L sichtbar/zusammenhängend: weitestes Punktpaar = Diagonale, Ecke = weitester Punkt davon.
    *  only the L connected: farthest pair = diagonal, corner = farthest point from it. */
   static double[][] lDreieck(double[][] h) {
      double best = -1;
      double[] a = null, c = null;
      for (int i = 0; i < h.length; i++)
         for (int j = i + 1; j < h.length; j++) {
            double d = abstand(h[i], h[j]);
            if (d > best) { best = d; a = h[i]; c = h[j]; }
         }
      if (a == null) return null;
      double[] b = null;
      double bd = -1;
      for (double[] p : h) {
         double d = Math.abs(kreuz(a, c, p));
         if (d > bd) { bd = d; b = p; }
      }
      if (b == null) return null;
      double[] d = {a[0] + c[0] - b[0], a[1] + c[1] - b[1]};
      return new double[][]{a, b, c, d};
   }

   /** Viereck um px Bildpunkte zur Mitte hin verkleinern (Ausgleich der Verbreiterung). / shrink by px. */
   static double[][] schrumpfen(double[][] q, double px) {
      double cx = 0, cy = 0;
      for (double[] p : q) { cx += p[0] / 4; cy += p[1] / 4; }
      double[][] r = new double[4][];
      for (int k = 0; k < 4; k++) {
         double dx = q[k][0] - cx, dy = q[k][1] - cy, l = Math.hypot(dx, dy);
         double f = l > px * 2 ? (l - px * 1.41) / l : 1;
         r[k] = new double[]{cx + dx * f, cy + dy * f};
      }
      return r;
   }

   /** Lage 0–7: Startecke und Umlaufsinn → Reihenfolge oben links, oben rechts, unten rechts, unten links.
    *  orientation 0–7: start corner and direction → order TL, TR, BR, BL. */
   static double[][] ordnen(double[][] q, int lage) {
      double[][] o = new double[4][];
      int start = lage & 3;
      boolean rueck = lage >= 4;
      for (int k = 0; k < 4; k++) o[k] = q[((rueck ? start - k : start + k) % 4 + 4) % 4];
      return o;
   }

   /** Homographie Einheitsquadrat → Viereck (Heckbert); bei einem Parallelogramm nur die affine Abbildung.
       Homography from the unit square to the quad (Heckbert); for a parallelogram only the affine map. */
   static double[] homographie(double[][] q) {
      double x0 = q[0][0], y0 = q[0][1], x1 = q[1][0], y1 = q[1][1];
      double x2 = q[2][0], y2 = q[2][1], x3 = q[3][0], y3 = q[3][1];
      double dx3 = x0 - x1 + x2 - x3, dy3 = y0 - y1 + y2 - y3;
      if (Math.abs(dx3) < 1e-9 && Math.abs(dy3) < 1e-9) {
         return new double[]{x1 - x0, x2 - x1, x0, y1 - y0, y2 - y1, y0, 0, 0};
      }
      double dx1 = x1 - x2, dx2 = x3 - x2, dy1 = y1 - y2, dy2 = y3 - y2;
      double den = dx1 * dy2 - dx2 * dy1;
      double a13 = (dx3 * dy2 - dx2 * dy3) / den, a23 = (dx1 * dy3 - dx3 * dy1) / den;
      return new double[]{x1 - x0 + a13 * x1, x3 - x0 + a23 * x3, x0,
                          y1 - y0 + a13 * y1, y3 - y0 + a23 * y3, y0, a13, a23};
   }

   /** Bildet (u, v) im Einheitsquadrat mit der Homographie auf Bildkoordinaten ab.
       Maps (u, v) in the unit square to image coordinates with the homography. */
   static double[] abbilden(double[] m, double u, double v) {
      double z = m[6] * u + m[7] * v + 1;
      return new double[]{(m[0] * u + m[1] * v + m[2]) / z, (m[3] * u + m[4] * v + m[5]) / z};
   }
}
