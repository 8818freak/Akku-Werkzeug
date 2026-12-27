// Mathias Akku-Werkzeug – Android-App (0.90, Achse ohne Leerlaufspitzen: Mac-App 0.9.1)
// Kleine Kurve eines Vorgangs (GET /api/v1/akkus/<nr>/kurve): Spannung (linke Achse) und Strom (rechte Achse, Entladen
// negativ) über der Zeit, in den gemeinsamen Kurvenfarben aus gestaltung.toml (kurve_spannung, kurve_strom), Achsen-
// beschriftung aus dem Textkatalog. Selbst gezeichnet (Canvas), keine Fremdbibliothek.
// small curve of a process: voltage (left axis) and current (right axis, discharge negative) over time, in the shared
// curve colours; axis labels from the catalogue. Drawn on a canvas, no third-party library.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

public class KurveView extends View {
   private double[][] punkte;                 // [s, V, A]
   private double[] achse;                    // Mac-App 0.9.1: {uMin, uMax} von der API oder null / from the API
   private String hinweis = "";
   private final Paint linieU = new Paint(Paint.ANTI_ALIAS_FLAG), linieI = new Paint(Paint.ANTI_ALIAS_FLAG),
         raster = new Paint(Paint.ANTI_ALIAS_FLAG), schrift = new Paint(Paint.ANTI_ALIAS_FLAG),
         rahmen = new Paint(Paint.ANTI_ALIAS_FLAG);
   private final float d;

   public KurveView(Context c) {
      super(c);
      d = c.getResources().getDisplayMetrics().density;
      linieU.setColor(c.getResources().getColor(R.color.kurve_spannung, null));
      linieI.setColor(c.getResources().getColor(R.color.kurve_strom, null));
      for (Paint p : new Paint[]{linieU, linieI}) {
         p.setStyle(Paint.Style.STROKE);
         p.setStrokeWidth(2 * d);
         p.setStrokeJoin(Paint.Join.ROUND);
      }
      boolean dunkel = (c.getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
            == android.content.res.Configuration.UI_MODE_NIGHT_YES;
      int leise = c.getResources().getColor(dunkel ? R.color.text_leise_dunkel : R.color.text_leise, null);
      raster.setColor(c.getResources().getColor(dunkel ? R.color.rand_dunkel : R.color.rand, null));
      raster.setStrokeWidth(d);
      raster.setPathEffect(new DashPathEffect(new float[]{4 * d, 4 * d}, 0));
      rahmen.setColor(leise);
      rahmen.setStyle(Paint.Style.STROKE);
      rahmen.setStrokeWidth(d);
      schrift.setColor(leise);
      schrift.setTextSize(c.getResources().getDimension(R.dimen.schrift_klein) * 0.9f);
      setContentDescription(T.k("detail.kurve"));
   }

   /** Punkte setzen (null = keine) und ggf. einen Hinweistext statt der Kurve. / set points or a note instead. */
   public void setzen(double[][] p, String text) {
      setzen(p, text, null);
   }

   /** Mac-App 0.9.1: mit Spannungsachse {uMin, uMax} der API (ohne Leerlaufspitzen); null = selbst rechnen
    *  (kern.KurvenAchse, gleiche Regeln). / with the API voltage axis; null = compute locally (same rules). */
   public void setzen(double[][] p, String text, double[] uAchse) {
      punkte = p;
      achse = uAchse;
      hinweis = text == null ? "" : text;
      invalidate();
   }

   static String achse(double v, int stellen) {
      return T.zahl(v, stellen);
   }

   // Zeichnet Rahmen, Achsen und Kurve; mit weniger als 2 Punkten nur den Hinweistext.
   // draws frame, axes and curve; with fewer than 2 points only the notice text.
   @Override
   protected void onDraw(Canvas c) {
      float w = getWidth(), h = getHeight();
      float links = 44 * d, rechts = 48 * d, oben = 22 * d, unten = 22 * d;
      float bx = links, by = oben, bw = w - links - rechts, bh = h - oben - unten;
      c.drawRect(bx, by, bx + bw, by + bh, rahmen);
      if (punkte == null || punkte.length < 2 || bw <= 0 || bh <= 0) {
         schrift.setTextAlign(Paint.Align.CENTER);
         c.drawText(hinweis, w / 2, h / 2, schrift);
         return;
      }
      double t0 = punkte[0][0], t1 = punkte[punkte.length - 1][0];
      // Mac-App 0.9.1: Spannungsachse ohne Leerlauf-/Abklemmspitzen (Strom ≈ 0), Rand schon enthalten
      // voltage axis without no-load/disconnect spikes (current ≈ 0), margin already included
      double uMin, uMax, iMin = 0, iMax = 0;
      if (achse != null && achse.length == 2 && achse[1] > achse[0]) {
         uMin = achse[0]; uMax = achse[1];
      } else {
         de.herbers.akkuwerkzeug.kern.KurvenAchse.Ergebnis e =
               de.herbers.akkuwerkzeug.kern.KurvenAchse.berechnen(punkte, 0);
         uMin = e.uMin; uMax = e.uMax;
      }
      for (double[] p : punkte) {
         iMin = Math.min(iMin, p[2]); iMax = Math.max(iMax, p[2]);
      }
      if (iMax - iMin < 0.01) { iMax += 0.01; }
      if (t1 <= t0) t1 = t0 + 1;
      // Raster und Achsen / grid and axes
      schrift.setTextAlign(Paint.Align.RIGHT);
      for (int k = 0; k <= 4; k++) {
         float y = by + bh * k / 4f;
         c.drawLine(bx, y, bx + bw, y, raster);
         double u = uMax - (uMax - uMin) * k / 4.0, i = iMax - (iMax - iMin) * k / 4.0;
         schrift.setColor(linieU.getColor());
         schrift.setTextAlign(Paint.Align.RIGHT);
         c.drawText(achse(u, 2), bx - 3 * d, y + 4 * d, schrift);
         schrift.setColor(linieI.getColor());
         schrift.setTextAlign(Paint.Align.LEFT);
         c.drawText(achse(i, 2), bx + bw + 3 * d, y + 4 * d, schrift);
      }
      if (iMin < 0 && iMax > 0) {             // Nullinie des Stroms / zero line of the current
         float y0 = (float) (by + bh * (iMax / (iMax - iMin)));
         c.drawLine(bx, y0, bx + bw, y0, rahmen);
      }
      schrift.setColor(rahmen.getColor());
      schrift.setTextAlign(Paint.Align.CENTER);
      for (int k = 0; k <= 4; k++) {
         float x = bx + bw * k / 4f;
         double s = (t1 - t0) * k / 4.0;
         c.drawText(s >= 3600 ? achse(s / 3600, 1) + " h" : Math.round(s / 60) + " min", x, by + bh + 15 * d, schrift);
      }
      // Kurven / curves
      Path pu = new Path(), pi = new Path();
      for (int n = 0; n < punkte.length; n++) {
         float x = (float) (bx + bw * (punkte[n][0] - t0) / (t1 - t0));
         double u = Math.max(uMin, Math.min(uMax, punkte[n][1]));     // an den Rand klemmen / clamp to the edge
         float yu = (float) (by + bh * (uMax - u) / (uMax - uMin));
         float yi = (float) (by + bh * (iMax - punkte[n][2]) / (iMax - iMin));
         if (n == 0) { pu.moveTo(x, yu); pi.moveTo(x, yi); } else { pu.lineTo(x, yu); pi.lineTo(x, yi); }
      }
      c.drawPath(pi, linieI);
      c.drawPath(pu, linieU);
      // Legende / legend
      schrift.setTextAlign(Paint.Align.LEFT);
      schrift.setColor(linieU.getColor());
      String lu = "— " + T.k("detail.spannung") + " (V)";
      c.drawText(lu, bx, by - 7 * d, schrift);
      schrift.setColor(linieI.getColor());
      String li = "— " + T.k("detail.strom") + " (A)";
      c.drawText(li, bx + schrift.measureText(lu) + 14 * d, by - 7 * d, schrift);
      schrift.setColor(rahmen.getColor());
      schrift.setTextAlign(Paint.Align.RIGHT);
      c.drawText(T.k("detail.zeit"), bx + bw, by - 7 * d, schrift);
   }
}
