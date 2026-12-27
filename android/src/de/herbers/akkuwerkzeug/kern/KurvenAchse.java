// Mathias Akku-Werkzeug – Android-App (Mac-App 0.9.1)
// Spannungsachse und Umax/Umin einer Vorgangskurve ohne Leerlauf-/Abklemmspitzen – dieselbe Rechnung wie
// src/pyalc7t/kurvenachse.py: Leerlauf = |I| unter max(1 mA, 0,5 % des größten Stroms); Umax/Umin nur aus
// Lastpunkten (ohne Lastpunkte aus allen; ab 0.9.2 ohne Spitzen über der oberen Achsgrenze); Achse aus dem 1.–99. Perzentil der Lastpunkte, echte Lastwerte bis 30 %
// der Spanne außerhalb noch einbezogen, 8 % Rand, mindestens 0,1 V Spanne. Rohdaten bleiben unverändert.
// voltage axis and Umax/Umin of a process curve without no-load/disconnect spikes – same calculation as
// src/pyalc7t/kurvenachse.py. Raw data stay unchanged.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class KurvenAchse {
   public static final double LEERLAUF_A = 0.001, LEERLAUF_ANTEIL = 0.005, AUSREISSER_SPANNE = 0.30,
         RAND = 0.08, MINDEST_SPANNE = 0.1;

   /** Ergebnis: Achsbereich uMin/uMax, Kennwerte umax/umin unter Last und die Anzahl der Lastpunkte.
    *  Result: axis range uMin/uMax, the umax/umin values under load and the number of load points. */
   public static final class Ergebnis {
      public double uMin, uMax, umax, umin;
      public int nLast;
   }

   private KurvenAchse() { }

   /** Leerlaufschwelle in A (inenn ≤ 0 → größter Strom der Kurve). / no-load threshold in A. */
   public static double schwelle(double[] stroeme, double inenn) {
      double bezug = inenn;
      if (!(bezug > 0)) {
         bezug = 0;
         for (double i : stroeme) bezug = Math.max(bezug, Math.abs(i));
      }
      return Math.max(LEERLAUF_A, LEERLAUF_ANTEIL * bezug);
   }

   /** Perzentil p (0–100) einer sortierten Liste mit linearer Interpolation (wie numpy).
    *  Percentile p (0–100) of a sorted list with linear interpolation (as numpy does). */
   static double perzentil(List<Double> s, double p) {
      if (s.size() == 1) return s.get(0);
      double k = (s.size() - 1) * p / 100.0;
      int f = (int) k, c = Math.min(f + 1, s.size() - 1);
      return s.get(f) + (s.get(c) - s.get(f)) * (k - f);
   }

   /** Punkte [s, V, A]; null bei weniger als einem Punkt. / points [s, V, A]; null without points. */
   public static Ergebnis berechnen(double[][] punkte, double inenn) {
      if (punkte == null || punkte.length == 0) return null;
      double[] is = new double[punkte.length];
      for (int n = 0; n < punkte.length; n++) is[n] = punkte[n].length > 2 ? punkte[n][2] : 0;
      double sw = schwelle(is, inenn);
      List<Double> last = new ArrayList<>(), alle = new ArrayList<>();
      for (int n = 0; n < punkte.length; n++) {
         alle.add(punkte[n][1]);
         if (Math.abs(is[n]) >= sw) last.add(punkte[n][1]);
      }
      List<Double> s = last.isEmpty() ? alle : last;
      Collections.sort(s);
      Ergebnis e = new Ergebnis();
      e.nLast = last.size();
      double sMin = s.get(0), sMax = s.get(s.size() - 1);
      double lo = perzentil(s, 1), hi = perzentil(s, 99);
      double spanne = Math.max(hi - lo, MINDEST_SPANNE);
      // Mac-App 0.9.2: Umax ohne Spitzen über der oberen Achsgrenze (wie kurvenachse.kennwerte, ab 3 Punkten)
      // 0.9.2: Umax without spikes above the upper axis limit (as kurvenachse.kennwerte, from 3 points on)
      e.umin = sMin;
      e.umax = sMax;
      if (s.size() >= 3) {
         double grenze = hi + AUSREISSER_SPANNE * spanne;
         for (int n = s.size() - 1; n >= 0; n--) {
            if (s.get(n) <= grenze) { e.umax = s.get(n); break; }
         }
      }
      if (sMin >= lo - AUSREISSER_SPANNE * spanne) lo = sMin;
      if (sMax <= hi + AUSREISSER_SPANNE * spanne) hi = sMax;
      if (hi - lo < MINDEST_SPANNE) {
         double m = (hi + lo) / 2;
         lo = m - MINDEST_SPANNE / 2;
         hi = m + MINDEST_SPANNE / 2;
      }
      double r = (hi - lo) * RAND;
      e.uMin = lo - r;
      e.uMax = hi + r;
      return e;
   }
}
