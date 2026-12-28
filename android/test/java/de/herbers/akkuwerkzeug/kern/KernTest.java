// Mathias Akku-Werkzeug – Android-App: Tests des reinen Java-Kerns am Mac (ohne Android).
// tests of the plain Java core on the Mac (no Android).
// Aufruf / usage: siehe android/test/kern_test.sh
package de.herbers.akkuwerkzeug.kern;

import java.io.BufferedReader;
import java.io.FileReader;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Random;

public class KernTest {
   static int fehler = 0;

   static void pruefe(boolean b, String text) {
      if (!b) { fehler++; System.out.println("FEHLER / FAIL: " + text); }
   }

   /** 0.90: gemeinsamer Textkatalog: assets/texte.json lesen, nachschlagen, Platzhalter, Mac-Fassung darüberlegen,
    *  und jeder Schlüssel T.k("…") im App-Quelltext muß im Katalog stehen (mit denselben Platzhaltern in DE und EN).
    *  0.90: shared catalogue: read, look up, placeholders, overlay, and every T.k("…") key of the app must exist. */
   static void texteTest() throws Exception {
      String json = new String(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get("assets/texte.json")),
            java.nio.charset.StandardCharsets.UTF_8);
      Texte k = new Texte();
      k.eingebaut(json);
      pruefe(k.anzahl() > 400, "Katalog hat " + k.anzahl() + " Texte");
      pruefe("Akku 12".equals(k.text("de", "detail.titel", "nummer", "12")), "detail.titel de");
      pruefe("Battery 12".equals(k.text("en", "detail.titel", "nummer", "12")), "detail.titel en");
      pruefe("3 of 9 batteries".equals(k.text("en", "liste.anzahl", "anzahl", 3, "gesamt", 9)), "liste.anzahl en");
      pruefe("gibt.es.nicht".equals(k.text("en", "gibt.es.nicht")), "unbekannter Schlüssel → Schlüssel");
      pruefe("Mathias Akku-Werkzeug".equals(k.text("en", "begriffe.programmname")), "Programmname bleibt deutsch");
      pruefe("#22aa44".equals(k.wert("zustand.s5.farbe")), "Gestaltung zustand.s5.farbe = " + k.wert("zustand.s5.farbe"));
      pruefe("✓".equals(k.wert("zustand.s5.symbol")), "Symbol zustand.s5");
      pruefe("".equals(k.wert("zustand.s9.farbe")), "unbekannter Gestaltungswert leer");
      String v = k.version();
      // Mac-Fassung darüberlegen: geänderter Text gilt, fehlender Schlüssel kommt weiter aus dem Asset
      // overlay the Mac version: changed text wins, a missing key still comes from the asset
      k.vomMac("{\"version\":\"abc\",\"de\":{\"detail.titel\":\"Akku Nr. {nummer}\"},\"en\":{}}");
      pruefe("Akku Nr. 7".equals(k.text("de", "detail.titel", "nummer", 7)), "Mac-Fassung überlagert");
      pruefe("Battery 7".equals(k.text("en", "detail.titel", "nummer", 7)), "Rückfall auf eingebauten Text");
      pruefe("abc".equals(k.version()) && !"abc".equals(v), "Version der Mac-Fassung");
      try {
         k.vomMac("{\"version\":\"x\"}");
         pruefe(false, "kaputte Mac-Fassung abgelehnt");
      } catch (IllegalArgumentException x) { /* richtig / correct */ }
      // Schlüssel im Quelltext / keys in the source
      Map<String, Object> m = Json.obj(Json.lesen(json));
      Map<String, Object> de = Json.obj(m.get("de")), en = Json.obj(m.get("en"));
      java.util.regex.Pattern rx = java.util.regex.Pattern.compile("T\\.k\\(\"([a-z0-9_]+\\.[a-z0-9_]+)\"(?!\\s*\\+)");
      java.util.regex.Pattern pl = java.util.regex.Pattern.compile("\\{([a-z_]+)\\}");
      int n = 0;
      java.io.File[] dateien = new java.io.File("src/de/herbers/akkuwerkzeug").listFiles((d, x) -> x.endsWith(".java"));
      for (java.io.File f : dateien) {
         if (f.getName().equals("T.java")) continue;               // nur Beispiele im Kommentar / examples only
         String q = new String(java.nio.file.Files.readAllBytes(f.toPath()), java.nio.charset.StandardCharsets.UTF_8);
         java.util.regex.Matcher mm = rx.matcher(q);
         while (mm.find()) {
            n++;
            String sch = mm.group(1);
            pruefe(de.containsKey(sch) && en.containsKey(sch), "Schlüssel fehlt im Katalog: " + sch + " (" + f.getName() + ")");
            if (de.containsKey(sch) && en.containsKey(sch)) {
               java.util.Set<String> a = new java.util.TreeSet<>(), b = new java.util.TreeSet<>();
               java.util.regex.Matcher x = pl.matcher(String.valueOf(de.get(sch)));
               while (x.find()) a.add(x.group(1));
               x = pl.matcher(String.valueOf(en.get(sch)));
               while (x.find()) b.add(x.group(1));
               pruefe(a.equals(b), "Platzhalter ungleich: " + sch);
            }
         }
         pruefe(!q.contains("T.t(\"") || f.getName().equals("T.java"), "noch T.t(…) in " + f.getName());
      }
      pruefe(n > 300, "Katalogaufrufe im Quelltext: " + n);
      System.out.println("Texte / texts: " + k.anzahl() + " im Katalog, " + n + " Aufrufe im Quelltext geprüft");
   }

   static List<Object[]> matrizen(String pfad) throws Exception {
      List<Object[]> l = new ArrayList<>();
      try (BufferedReader r = new BufferedReader(new FileReader(pfad, java.nio.charset.StandardCharsets.UTF_8))) {
         String t;
         while ((t = r.readLine()) != null) {
            int n = Integer.parseInt(r.readLine().trim());
            boolean[][] m = new boolean[n][n];
            for (int y = 0; y < n; y++) {
               String z = r.readLine();
               for (int x = 0; x < n; x++) m[y][x] = z.charAt(x) == '1';
            }
            l.add(new Object[]{t, m});
         }
      }
      return l;
   }

   /** Mac-App 0.9.1: Spannungsachse ohne Leerlauf-/Abklemmspitzen (wie kurvenachse.py, Akku 53 aus dem Handytest).
    *  voltage axis without no-load/disconnect spikes (as kurvenachse.py). */
   /** 0.9.3: Kennung der Fehlerantwort („benutzeranmeldung_aus“) kommt in Api.Fehler an.
    *  0.9.3: the identifier of an error answer reaches Api.Fehler. */
   static void fehlerKennungTest() {
      Api.Fehler f = Api.fehlerAus(403, Json.lesen("{\"ok\":false,\"code\":\"benutzeranmeldung_aus\",\"meldung\":\"aus\"}"));
      pruefe(f.code == 403 && "benutzeranmeldung_aus".equals(f.kennung) && "aus".equals(f.getMessage()), "Fehlerkennung 403");
      Api.Fehler g = Api.fehlerAus(401, Json.lesen("{\"fehler\":\"Token fehlt\"}"));
      pruefe(g.kennung.isEmpty() && "Token fehlt".equals(g.getMessage()), "Fehler ohne Kennung");
      pruefe("HTTP 500".equals(Api.fehlerAus(500, null).getMessage()), "Fehler ohne Antwort");
   }

   static void kurvenAchseTest() {
      double[][] p = new double[122][];
      p[0] = new double[]{0, 1.20, 0};
      for (int k = 1; k < 120; k++) p[k] = new double[]{k * 10, 1.50 - 0.25 * Math.pow(1 - k / 120.0, 2), 0.3};
      p[120] = new double[]{1200, 17.9, 0};
      p[121] = new double[]{1210, 17.9, 0};
      KurvenAchse.Ergebnis e = KurvenAchse.berechnen(p, 0);
      pruefe(e.umax < 1.6 && e.umax > 1.4, "Umax ohne Spitze: " + e.umax);
      pruefe(e.uMax < 1.8 && e.uMin > 1.0, "Achse ohne Spitze: " + e.uMin + "…" + e.uMax);
      pruefe(e.nLast == 119, "Lastpunkte: " + e.nLast);
      KurvenAchse.Ergebnis f = KurvenAchse.berechnen(new double[][]{{0, 1.3, 0}, {1, 1.31, 0}}, 0);
      pruefe(f.nLast == 0 && f.umax == 1.31 && f.uMax - f.uMin >= 0.1, "ohne Lastpunkte alle Punkte");
      pruefe(Math.abs(KurvenAchse.schwelle(new double[]{0, 2}, 0) - 0.01) < 1e-9, "Schwelle 0,5 %");
      pruefe(KurvenAchse.berechnen(null, 0) == null, "null ohne Punkte");
   }

   /** Mac-App 0.9.3: Rolle „Einfach“ aus /api/v1/ich erkennen, Reiter und Ampel der einfachen Oberfläche,
    *  403-Ablehnung mit Kennung „einfach“. / 0.9.3: recognise the role "Simple", tabs, traffic light, 403 refusal. */
   static void rolleTest() {
      pruefe(Rolle.einfach(Json.obj(Json.lesen("{\"name\":\"anna\",\"rolle\":\"einfach\",\"einfach\":true}"))), "einfach erkannt");
      pruefe(Rolle.einfach(Json.obj(Json.lesen("{\"rolle\":\"einfach\"}"))), "einfach nur aus rolle");
      pruefe(Rolle.einfach(Json.obj(Json.lesen("{\"sprache\":\"\",\"einfach\":true}"))), "einfach aus ich/sprache");
      pruefe(!Rolle.einfach(Json.obj(Json.lesen("{\"rolle\":\"bediener\",\"einfach\":false}"))), "Bediener nicht einfach");
      pruefe(!Rolle.einfach(Json.obj(Json.lesen("{\"rolle\":\"verwalter\"}"))), "alter Dienst ohne Feld");
      pruefe(!Rolle.einfach(null), "Token-Zugang ohne ich");
      pruefe("einfach".equals(Rolle.reiter(true, "akkus")) && "einfach".equals(Rolle.reiter(true, "lotse")), "Reiter gesperrt");
      pruefe("einstellungen".equals(Rolle.reiter(true, "einstellungen")), "Einstellungen/Konto bleibt");
      pruefe("uebersicht".equals(Rolle.reiter(false, "einfach")) && "akkus".equals(Rolle.reiter(false, "akkus")), "normal");
      pruefe(Rolle.REITER_EINFACH.length == 2, "zwei Reiter");
      pruefe("gut".equals(Rolle.farbe("fertig")) && "fehler".equals(Rolle.farbe("problem"))
            && "warnung".equals(Rolle.farbe("laeuft")) && "rand".equals(Rolle.farbe("frei")), "Ampelfarben");
      Api.Fehler f = Api.fehlerAus(403, Json.lesen("{\"ok\":false,\"code\":\"einfach\",\"meldung\":\"nicht möglich\"}"));
      pruefe(Rolle.einfachFehler(f) && "nicht möglich".equals(f.getMessage()), "403 einfach erkannt");
      pruefe(!Rolle.einfachFehler(Api.fehlerAus(403, Json.lesen("{\"meldung\":\"Recht fehlt\"}"))), "anderes 403");
      pruefe(!Rolle.einfachFehler(new RuntimeException("x")), "kein Api-Fehler");
   }

   public static void main(String[] a) throws Exception {
      jsonTest();
      kopplungTest();
      PinningTest.alle();                     // 0.9.3: HTTPS-Kopplung und Pinning / HTTPS pairing and pinning
      VerbindungTest.alle();                  // 0.9.3: alle Verbindungswege von Api / all connection paths of Api
      texteTest();
      kurvenAchseTest();
      fehlerKennungTest();
      rolleTest();
      List<Object[]> ms = matrizen(a[0]);
      Random zufall = new Random(42);
      // 1. direkt aus dem Raster / straight from the grid
      for (Object[] e : ms) {
         String t = DataMatrix.dekodieren((boolean[][]) e[1]);
         pruefe(e[0].equals(t), "Raster " + e[0] + " → " + t);
      }
      // 2. Fehlerkorrektur: so viele Module kippen, wie sicher korrigierbar / flip correctable number of modules
      for (Object[] e : ms) {
         boolean[][] m = kopie((boolean[][]) e[1]);
         int n = m.length;
         int[] g = DataMatrix.groesse(n);
         int kipp = g[4] / 2;
         int gekippt = 0;
         java.util.Set<String> schon = new java.util.HashSet<>();
         while (gekippt < kipp) {
            int y = 1 + zufall.nextInt(n - 2), x = 1 + zufall.nextInt(n - 2);
            if (DataMatrix.muster(n, y, x) != null || !schon.add(y + "," + x)) continue;
            m[y][x] = !m[y][x];
            gekippt++;
         }
         String t = DataMatrix.dekodieren(m);
         pruefe(e[0].equals(t), "RS " + e[0] + " (" + kipp + " Module) → " + t);
      }
      // 3. gerenderte Bilder / rendered images
      int gut = 0, alle = 0;
      long zeit = 0;
      double[] winkel = {0, 7, 17, 45, 90, 133, 200, 290};
      int[] modulPx = {3, 4, 6, 10};
      for (Object[] e : ms) {
         if (((String) e[0]).length() > 40) continue;      // große Symbole nur im Rastertest / big ones grid only
         for (double w : winkel)
            for (int mp : modulPx)
               for (int schief = 0; schief < 2; schief++) {
                  boolean[][] m = (boolean[][]) e[1];
                  int bw = 640, bh = 480;
                  int[] bild = rendern(m, bw, bh, mp, w, schief == 1, zufall);
                  long t0 = System.nanoTime();
                  String t = DataMatrixSucher.suchenGrau(bild, bw, bh);
                  zeit += System.nanoTime() - t0;
                  alle++;
                  if (e[0].equals(t)) gut++;
                  else if (t != null) pruefe(false, "FALSCH gelesen / misread " + e[0] + " → " + t);
                  else if (mp >= 4) System.out.println("  nicht gefunden / not found: " + e[0] + " w=" + w + " px=" + mp + " schief=" + schief);
               }
      }
      System.out.printf("Bilder / images: %d von %d gelesen, %.1f ms je Bild%n", gut, alle, zeit / 1e6 / alle);
      pruefe(gut >= alle * 0.95, "Leserate unter 95 % / read rate below 95 %");
      // 4. mDNS-Paket / mDNS packet
      byte[] q = Mdns.anfrage("akkuwerkzeug.local");
      byte[] antwort = new byte[q.length + 16];
      System.arraycopy(q, 0, antwort, 0, q.length);
      antwort[7] = 1;                                     // eine Antwort / one answer
      int p = q.length;
      antwort[p++] = (byte) 0xC0; antwort[p++] = 12;      // Name per Zeiger / name via pointer
      antwort[p++] = 0; antwort[p++] = 1; antwort[p++] = (byte) 0x80; antwort[p++] = 1;
      antwort[p++] = 0; antwort[p++] = 0; antwort[p++] = 0; antwort[p++] = 120;
      antwort[p++] = 0; antwort[p++] = 4;
      antwort[p++] = (byte) 192; antwort[p++] = (byte) 168; antwort[p++] = 1; antwort[p++] = 77;
      pruefe("192.168.1.77".equals(Mdns.antwort(antwort, p, "akkuwerkzeug.local")), "mDNS-Antwort / answer");
      // 5. Adressen / addresses
      pruefe(Api.basisAus("akkuwerkzeug.local").equals("http://akkuwerkzeug.local:8657"), "basis 1");
      pruefe(Api.basisAus("http://192.168.1.5:9000/").equals("http://192.168.1.5:9000"), "basis 2");
      pruefe(Api.basisAus(" 10.0.2.2 ").equals("http://10.0.2.2:8657"), "basis 3");
      boolean geworfen = false;
      try { Api.basisAus("ftp://x"); } catch (IllegalArgumentException x) { geworfen = true; }
      pruefe(geworfen, "basis ftp");
      System.out.println(fehler == 0 ? "KERN OK" : "KERN: " + fehler + " Fehler");
      System.exit(fehler == 0 ? 0 : 1);
   }

   // 0.86: Kopplungscode zerlegen / parse pairing code
   static void kopplungTest() {
      Kopplung k = Kopplung.zerlegen("AWV1:192.168.1.5,rechner.local:8657:K5ZDQ3GHKQ");
      pruefe(k != null && k.adressen.size() == 2 && k.port == 8657 && k.code.equals("K5ZDQ3GHKQ"), "Kopplung zerlegen");
      pruefe(k.basen().get(1).equals("http://rechner.local:8657"), "Kopplung Basis");
      pruefe(Kopplung.zerlegen("AW:12") == null, "Kopplung: Akku-Etikett ist kein Code");
      pruefe(Kopplung.zerlegen("AWV1::8657:X") == null, "Kopplung ohne Adresse");
      pruefe(Kopplung.zerlegen("AWV1:a:99999:X") == null, "Kopplung Port ungültig");
      pruefe(Kopplung.zerlegen("AWV1:a/b:8657:X") == null, "Kopplung Adresse ungültig");
   }

   static void jsonTest() {
      Object o = Json.lesen("{\"a\": [1, 2.5, \"x\\u00e4\\n\", true, null], \"b\": {\"c\": -3e2}}");
      Map<String, Object> m = Json.obj(o);
      pruefe(Json.arr(m.get("a")).size() == 5, "json liste");
      pruefe(Json.str(Json.obj(m.get("b")), "c").equals("-300"), "json zahl");
      pruefe(Json.lesen(Json.schreiben(o)).equals(o), "json rund");
      pruefe("xä\n".equals(Json.arr(m.get("a")).get(2)), "json text");
   }

   static boolean[][] kopie(boolean[][] m) {
      boolean[][] k = new boolean[m.length][];
      for (int i = 0; i < m.length; i++) k[i] = m[i].clone();
      return k;
   }

   /** Symbol mit Drehung, leichter Schrägsicht, Unschärfe, Rauschen, Helligkeitsverlauf und Störtext zeichnen.
    *  render the symbol with rotation, slight perspective, blur, noise, lighting gradient and clutter. */
   static int[] rendern(boolean[][] m, int w, int h, int modulPx, double winkelGrad, boolean schief, Random z) {
      int n = m.length;
      double seite = n * modulPx;
      double cx = w / 2.0 + z.nextInt(41) - 20, cy = h / 2.0 + z.nextInt(31) - 15;
      double a = Math.toRadians(winkelGrad);
      double[][] q = new double[4][];
      double[][] ecken = {{-0.5, -0.5}, {0.5, -0.5}, {0.5, 0.5}, {-0.5, 0.5}};
      for (int k = 0; k < 4; k++) {
         double ex = ecken[k][0] * seite, ey = ecken[k][1] * seite;
         if (schief) { double f = 1 + 0.08 * ecken[k][1] * 2; ex *= f; }   // Trapez / keystone
         q[k] = new double[]{cx + ex * Math.cos(a) - ey * Math.sin(a), cy + ex * Math.sin(a) + ey * Math.cos(a)};
      }
      double[] hm = DataMatrixSucher.homographie(q);
      double[] inv = invertieren(hm);
      double[] bild = new double[w * h];
      for (int y = 0; y < h; y++)
         for (int x = 0; x < w; x++) {
            double s = 0;
            for (int sy = 0; sy < 2; sy++)
               for (int sx = 0; sx < 2; sx++) {
                  double px = x + 0.25 + 0.5 * sx, py = y + 0.25 + 0.5 * sy;
                  double zz = inv[6] * px + inv[7] * py + inv[8];
                  double u = (inv[0] * px + inv[1] * py + inv[2]) / zz, v = (inv[3] * px + inv[4] * py + inv[5]) / zz;
                  double wert;
                  if (u >= 0 && u < 1 && v >= 0 && v < 1) wert = m[(int) (v * n)][(int) (u * n)] ? 35 : 220;
                  else if (u > -0.15 && u < 2.3 && v > -0.15 && v < 1.15) {
                     // Etikett mit Störtext rechts (Nummer) / label with clutter text on the right
                     boolean text = u > 1.25 && u < 2.1 && v > 0.3 && v < 0.7 && ((int) (u * 9) % 2 == 0);
                     wert = text ? 40 : 220;
                  } else wert = 110;
                  s += wert;
               }
            bild[y * w + x] = s / 4;
         }
      int[] erg = new int[w * h];
      for (int y = 0; y < h; y++)
         for (int x = 0; x < w; x++) {
            double s = 0;
            int c = 0;
            for (int dy = -1; dy <= 1; dy++)
               for (int dx = -1; dx <= 1; dx++) {
                  int xx = Math.min(w - 1, Math.max(0, x + dx)), yy = Math.min(h - 1, Math.max(0, y + dy));
                  s += bild[yy * w + xx]; c++;
               }
            double v = s / c * (0.75 + 0.35 * x / w) + z.nextGaussian() * 8;
            erg[y * w + x] = (int) Math.max(0, Math.min(255, v));
         }
      return erg;
   }

   static double[] invertieren(double[] hm) {
      double a = hm[0], b = hm[1], c = hm[2], d = hm[3], e = hm[4], f = hm[5], g = hm[6], hh = hm[7], i = 1;
      double A = e * i - f * hh, B = -(d * i - f * g), C = d * hh - e * g;
      double D = -(b * i - c * hh), E = a * i - c * g, F = -(a * hh - b * g);
      double G = b * f - c * e, H = -(a * f - c * d), I = a * e - b * d;
      return new double[]{A, D, G, B, E, H, C, F, I};
   }
}
