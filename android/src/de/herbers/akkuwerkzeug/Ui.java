// Mathias Akku-Werkzeug – Android-App
// Kleine Bausteine für die im Code aufgebaute Oberfläche (keine Fremdbibliotheken, kein AndroidX).
// 0.90: Farben, Abstände und Schriftgrößen aus den gemeinsamen Gestaltungswerten (res/values/colors.xml, dimens.xml,
// erzeugt aus src/pyalc7t/gestaltung.toml) – gleiche Zustandsfarben und -symbole wie Desktop und Webseite.
// small building blocks for the code-built UI (no third-party libraries, no AndroidX).
// 0.90: colours, spacing and type sizes from the shared design values – same state colours/symbols as desktop/web.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Sammlung statischer Oberflächen-Bausteine; keine Instanzen. / collection of static UI building blocks; no instances. */
public final class Ui {
   private Ui() {}

   /** dp in Pixel umrechnen. / convert dp to pixels. */
   public static int dp(Context c, int d) {
      return Math.round(d * c.getResources().getDisplayMetrics().density);
   }

   /** Farben und Maße aus den Ressourcen übernehmen (einmal je Prozeß). / take colours and sizes from resources. */
   public static void init(Context c) {
      android.content.res.Resources r = c.getResources();
      GRUEN = r.getColor(R.color.gut, null);
      ROT = r.getColor(R.color.fehler, null);
      GELB = r.getColor(R.color.warnung, null);
      BLAU = r.getColor(R.color.primaer, null);
      GRAU = r.getColor(R.color.gesundheit_grau, null);
      T.init(c);
   }

   /** Schriftgröße aus dimens.xml (sp) in Pixeln setzen. / set a text size from dimens.xml. */
   static void schrift(TextView t, int dimen) {
      t.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, t.getResources().getDimension(dimen));
   }

   static int mass(Context c, int dimen) { return c.getResources().getDimensionPixelSize(dimen); }

   /** Farbe und Symbol eines Kanalzustands (Statuscode 0–6) wie Desktop/Webseite. / state colour + symbol. */
   static final int[] ZUSTAND_FARBE = {R.color.zustand_s0, R.color.zustand_s1, R.color.zustand_s2, R.color.zustand_s3,
         R.color.zustand_s4, R.color.zustand_s5, R.color.zustand_s6};

   /** Zustandsfarbe; der Code wird auf 0–6 begrenzt. / state colour; the code is clamped to 0–6. */
   public static int zustandFarbe(Context c, int code) {
      return c.getResources().getColor(ZUSTAND_FARBE[Math.max(0, Math.min(6, code))], null);
   }

   /** Zustandssymbol aus den Texten, sonst ein Punkt. / state symbol from the texts, else a dot. */
   public static String zustandSymbol(int code) {
      String s = T.wert("zustand.s" + Math.max(0, Math.min(6, code)) + ".symbol");
      return s.isEmpty() ? "•" : s;
   }

   /** Gesundheitsfarbe (Stufe 0–3, sonst grau). / health colour (level 0–3, else grey). */
   public static int gesundheitFarbe(Context c, Object stufe, boolean keineDaten) {
      int[] f = {R.color.gesundheit_g0, R.color.gesundheit_g1, R.color.gesundheit_g2, R.color.gesundheit_g3};
      int i = -1;
      if (stufe instanceof Number) i = ((Number) stufe).intValue();
      return c.getResources().getColor(keineDaten || i < 0 || i > 3 ? R.color.gesundheit_grau : f[i], null);
   }

   /** Gesundheitssymbol der Stufe; ohne Stufe ein leerer Kreis. / health symbol of the level; no level gives an empty circle. */
   public static String gesundheitSymbol(Object stufe) {
      if (!(stufe instanceof Number)) return "○";
      String s = T.wert("gesundheit.symbol_g" + ((Number) stufe).intValue());
      return s.isEmpty() ? "●" : s;
   }

   /** Fälligkeitsfarbe (ueberfaellig, faellig, bald, ok); alles andere gilt als ok.
    *  Due colour (overdue, due, soon, ok); anything else counts as ok. */
   public static int faelligFarbe(Context c, String art) {
      switch (art == null ? "" : art) {
         case "ueberfaellig": return c.getResources().getColor(R.color.faellig_ueberfaellig, null);
         case "faellig": return c.getResources().getColor(R.color.faellig_faellig, null);
         case "bald": return c.getResources().getColor(R.color.faellig_bald, null);
         default: return c.getResources().getColor(R.color.faellig_ok, null);
      }
   }

   /** Normaler Text in der Grundschrift. / plain text in the base font size. */
   public static TextView text(Context c, String s) {
      TextView t = new TextView(c);
      t.setText(s);
      schrift(t, R.dimen.schrift);
      t.setTextIsSelectable(false);
      return t;
   }

   /** Überschrift: groß, fett, mit Abstand. / heading: large, bold, with spacing. */
   public static TextView titel(Context c, String s) {
      TextView t = text(c, s);
      schrift(t, R.dimen.schrift_gross);
      t.setTypeface(Typeface.DEFAULT_BOLD);
      t.setPadding(0, mass(c, R.dimen.abstand_gross), 0, mass(c, R.dimen.abstand));
      return t;
   }

   /** Kleiner, etwas blasserer Text für Hinweise. / small, slightly faded text for hints. */
   public static TextView klein(Context c, String s) {
      TextView t = text(c, s);
      schrift(t, R.dimen.schrift_klein);
      t.setAlpha(0.8f);
      return t;
   }

   /** Knopf, der nicht in Großbuchstaben erscheint. / button that is not shown in capitals. */
   public static Button knopf(Context c, String s, View.OnClickListener l) {
      Button b = new Button(c);
      b.setText(s);
      b.setAllCaps(false);
      b.setOnClickListener(l);
      return b;
   }

   /** 0.87: Reiterknopf: eine Zeile, Schrift paßt sich der Breite an (auch bei großer Systemschrift), gewählter
    *  Reiter fett und hervorgehoben.
    *  0.87: tab button: one line, text shrinks to fit the width (also with large system font), chosen tab bold. */
   public static Button reiterKnopf(Context c, String s, boolean gewaehlt, View.OnClickListener l) {
      Button b = knopf(c, s, l);
      // nur maxLines (kein setSingleLine/Ellipsize – damit schaltet Android die automatische Schriftgröße ab)
      // maxLines only (no setSingleLine/ellipsize – those switch off Android's auto text size)
      b.setMaxLines(1);
      int p = dp(c, 2);
      b.setPadding(p, 0, p, 0);
      b.setMinWidth(0);
      b.setMinimumWidth(0);
      b.setMinHeight(mass(c, R.dimen.knopf_hoehe));
      b.setMinimumHeight(mass(c, R.dimen.knopf_hoehe));
      float fs = c.getResources().getConfiguration().fontScale;
      // Größe in Pixeln: höchstens 15 sp, mindestens 9 dp – so paßt „Verbindung“ auch bei 960 px und großer Schrift
      // size in pixels: at most 15 sp, at least 9 dp – so "Verbindung" fits even at 960 px and large font
      float dichte = c.getResources().getDisplayMetrics().density;
      int max = Math.round(15 * fs * dichte), min = Math.round(9 * dichte);
      if (max <= min) max = min + 1;
      b.setAutoSizeTextTypeUniformWithConfiguration(min, max, 1, android.util.TypedValue.COMPLEX_UNIT_PX);
      if (gewaehlt) {
         b.setTypeface(Typeface.DEFAULT_BOLD);
         GradientDrawable g = new GradientDrawable();
         g.setColor(Color.argb(60, Color.red(BLAU), Color.green(BLAU), Color.blue(BLAU)));
         g.setStroke(dp(c, 2), BLAU);
         g.setCornerRadius(mass(c, R.dimen.ecke));
         b.setBackground(g);
      } else {
         b.setAlpha(0.75f);
      }
      // Mac-App 0.9.2: „gewählt“ aus dem Katalog statt zweisprachig fest / "selected" from the catalogue
      b.setContentDescription(s + (gewaehlt ? " (" + T.k("allgemein_app.gewaehlt") + ")" : ""));
      return b;
   }

   /** Großer Knopf für die Schnellwahl (Handschuhe, Werkstatt). / big button for quick actions. */
   public static Button grosserKnopf(Context c, String s, int farbe, View.OnClickListener l) {
      Button b = knopf(c, s, l);
      schrift(b, R.dimen.schrift_gross);
      b.setTextColor(c.getResources().getColor(R.color.primaer_text, null));
      GradientDrawable g = new GradientDrawable();
      g.setColor(farbe);
      g.setCornerRadius(mass(c, R.dimen.ecke));
      b.setBackground(g);
      b.setMinHeight(dp(c, 64));
      return b;
   }

   /** Einzeiliges Eingabefeld, auf Wunsch als Paßwortfeld, ohne Vorschläge der Tastatur.
    *  Single-line input field, optionally a password field, without keyboard suggestions. */
   public static EditText feld(Context c, String hinweis, String wert, boolean passwort) {
      EditText e = new EditText(c);
      e.setHint(hinweis);
      e.setText(wert);
      e.setSingleLine(true);
      e.setInputType(passwort ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
            : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
      return e;
   }

   /** Waagrechte Zeile, alle Elemente gleich breit. / horizontal row, all elements of equal width. */
   public static LinearLayout zeile(Context c, View... v) {
      LinearLayout l = new LinearLayout(c);
      l.setOrientation(LinearLayout.HORIZONTAL);
      for (View x : v) l.addView(x, new LinearLayout.LayoutParams(0, -2, 1));
      return l;
   }

   /** Senkrechte Spalte für untereinander liegende Elemente. / vertical column for stacked elements. */
   public static LinearLayout spalte(Context c) {
      LinearLayout l = new LinearLayout(c);
      l.setOrientation(LinearLayout.VERTICAL);
      return l;
   }

   /** Karte mit farbigem Rand links (Zustand). / card with coloured state border. */
   public static LinearLayout karte(Context c, int farbe) {
      LinearLayout l = spalte(c);
      GradientDrawable g = new GradientDrawable();
      g.setColor(Color.argb(28, Color.red(farbe), Color.green(farbe), Color.blue(farbe)));
      g.setStroke(dp(c, 2), farbe);
      g.setCornerRadius(mass(c, R.dimen.ecke));
      l.setBackground(g);
      int p = mass(c, R.dimen.abstand) + dp(c, 2);
      l.setPadding(p, p, p, p);
      LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
      lp.setMargins(0, mass(c, R.dimen.abstand_klein), 0, mass(c, R.dimen.abstand_klein));
      l.setLayoutParams(lp);
      return l;
   }

   /** Grundfarben (aus colors.xml, siehe init). / basic colours (from colors.xml, see init). */
   public static int GRUEN = 0xff22aa44, BLAU = 0xff2b5d8a, ROT = 0xffdd2222, GRAU = 0xff888888, GELB = 0xffcc9900;

   /** Farbiges Kästchen mit Symbol und Text (Zustand, Gesundheit). / coloured chip with symbol and text. */
   public static TextView marke(Context c, String text, int farbe) {
      TextView t = new TextView(c);
      t.setText(text);
      schrift(t, R.dimen.schrift_klein);
      t.setTypeface(Typeface.DEFAULT_BOLD);
      double hell = 0.299 * Color.red(farbe) + 0.587 * Color.green(farbe) + 0.114 * Color.blue(farbe);
      t.setTextColor(hell > 150 ? Color.BLACK : Color.WHITE);
      GradientDrawable g = new GradientDrawable();
      g.setColor(farbe);
      g.setCornerRadius(mass(c, R.dimen.ecke));
      t.setBackground(g);
      int p = mass(c, R.dimen.abstand_klein);
      t.setPadding(p * 2, p / 2, p * 2, p / 2);
      return t;
   }
}
