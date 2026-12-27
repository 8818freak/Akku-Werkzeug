// Mathias Akku-Werkzeug – Android-App (0.90)
// Akkutyp nach Eigenschaften suchen (GET /api/v1/akkutypen/suche): Formular mit allen Merkmalen (Chemie, Nennspannung,
// Zellen, Kapazität von/bis, Bauform, Länge, Durchmesser, Gewicht, Stecker, Hersteller, Freitext, Quelle). Gerechnet
// wird im Mac-Dienst; die App zeigt die Rangfolge: exakte Treffer zuerst, Trefferquote als Balken, je Merkmal paßt /
// paßt nicht / Abweichung in %.
// find battery types by properties: form with all properties; ranking computed in the Mac service; the app shows
// exact matches first, the match as a bar and per property matches / does not match / deviation in %.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.MenuItem;
import android.view.View;
import android.widget.AutoCompleteTextView;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;

// Bildschirm „Akkutyp suchen“: Formular oben, Ergebnisliste darunter (beides in einer Rollfläche).
// screen "find battery type": form at the top, result list below (both in one scroll view).
public class TypsucheActivity extends Basis {
   static final String[] ZAHLFELDER = {"spannung", "zellen", "kapazitaet_von", "kapazitaet_bis", "laenge", "durchmesser", "gewicht"};
   static final String[] TEXTFELDER = {"stecker", "hersteller", "freitext"};
   static final String[] QUELLEN = {"alle", "eigene", "katalog"};
   static final List<String> BAUFORMEN = Arrays.asList("AAA", "AA", "C", "D", "9V", "N", "A", "SubC", "4/5 SubC", "18650",
         "21700", "14500", "16340", "26650", "CR123A", "LR44");

   private LinearLayout inhalt, ergebnis;
   private ScrollView rollen;
   private Spinner chemie;
   private AutoCompleteTextView bauform;
   private final Map<String, EditText> felder = new LinkedHashMap<>();
   private RadioGroup quelle;

   // Aufbau: Statuszeile (für Verbindungsfehler), Rollfläche mit Formular; Zurück-Pfeil in der Titelleiste.
   // layout: status line (for connection errors), scroll view with the form; back arrow in the title bar.
   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      LinearLayout wurzel = Ui.spalte(this);
      statuszeile = Ui.klein(this, "");
      int p = Ui.dp(this, 12);
      statuszeile.setPadding(p, Ui.dp(this, 4), p, 0);
      statuszeile.setVisibility(View.GONE);
      wurzel.addView(statuszeile);
      rollen = new ScrollView(this);
      inhalt = Ui.spalte(this);
      inhalt.setPadding(p, 0, p, Ui.dp(this, 24));
      rollen.addView(inhalt);
      wurzel.addView(rollen, new LinearLayout.LayoutParams(-1, 0, 1));
      setContentView(wurzel);
      setTitle(T.k("nav.typsuche"));
      if (getActionBar() != null) getActionBar().setDisplayHomeAsUpEnabled(true);
      formular();
   }

   // Zurück-Pfeil schließt den Bildschirm. / the back arrow closes the screen.
   @Override
   public boolean onOptionsItemSelected(MenuItem m) {
      if (m.getItemId() == android.R.id.home) { finish(); return true; }
      return super.onOptionsItemSelected(m);
   }

   void formular() {
      inhalt.addView(Ui.titel(this, T.k("typsuche.titel")));
      inhalt.addView(Ui.klein(this, T.k("typsuche.erklaerung")));
      List<String> ch = new ArrayList<>();
      ch.add("–");
      for (String x : MainActivity.AKKUTYPEN) ch.add(T.k("chemie." + x));
      chemie = auswahl(ch, 0);
      beschriftet(inhalt, T.k("typsuche.chemie"), chemie);
      LinearLayout z1 = Ui.spalte(this), z2 = Ui.spalte(this);
      zahlFeld(z1, "spannung", T.zahl(1.2, 1));   // Mac-App 0.9.2: Beispiel mit Dezimalzeichen der Sprache / example with the language decimal sign
      zahlFeld(z2, "zellen", "1");
      inhalt.addView(Ui.zeile(this, z1, z2));
      LinearLayout k1 = Ui.spalte(this), k2 = Ui.spalte(this);
      zahlFeld(k1, "kapazitaet_von", "1900");
      zahlFeld(k2, "kapazitaet_bis", "2100");
      inhalt.addView(Ui.zeile(this, k1, k2));
      bauform = vorschlagFeld(BAUFORMEN, "", "AA, 18650 …");
      beschriftet(inhalt, T.k("typsuche.bauform"), bauform);
      LinearLayout m1 = Ui.spalte(this), m2 = Ui.spalte(this), m3 = Ui.spalte(this);
      zahlFeld(m1, "laenge", "50");
      zahlFeld(m2, "durchmesser", "14");
      zahlFeld(m3, "gewicht", "26");
      inhalt.addView(Ui.zeile(this, m1, m2, m3));
      for (String f : TEXTFELDER) {
         EditText e = Ui.feld(this, "", "", false);
         felder.put(f, e);
         beschriftet(inhalt, T.k("typsuche." + f), e);
      }
      quelle = new RadioGroup(this);
      for (int i = 0; i < QUELLEN.length; i++) {
         RadioButton rb = new RadioButton(this);
         rb.setId(5000 + i);
         rb.setText(T.k("typsuche.quelle_" + QUELLEN[i]));
         quelle.addView(rb);
      }
      quelle.check(5000);
      beschriftet(inhalt, T.k("typsuche.quelle"), quelle);
      inhalt.addView(Ui.zeile(this,
            Ui.knopf(this, T.k("knopf.zuruecksetzen"), v -> {
               chemie.setSelection(0);
               bauform.setText("");
               for (EditText e : felder.values()) e.setText("");
               quelle.check(5000);
               ergebnis.removeAllViews();
            }),
            Ui.grosserKnopf(this, T.k("knopf.suchen"), Ui.BLAU, v -> suchen())));
      ergebnis = Ui.spalte(this);
      inhalt.addView(ergebnis);
   }

   void zahlFeld(LinearLayout ziel, String name, String beispiel) {
      EditText e = Ui.feld(this, beispiel, "", false);
      e.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
      e.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      felder.put(name, e);
      beschriftet(ziel, T.k("typsuche." + name), e);
   }

   /** Parameter aus dem Formular (leere Felder zählen nicht). / parameters from the form (empty fields ignored). */
   String parameter() {
      Map<String, String> p = new LinkedHashMap<>();
      int c = chemie.getSelectedItemPosition();
      if (c > 0) p.put("chemie", String.valueOf(c - 1));            // Gerätezahl / device number
      for (Map.Entry<String, EditText> x : felder.entrySet()) {
         String w = x.getValue().getText().toString().trim();
         if (Arrays.asList(ZAHLFELDER).contains(x.getKey())) w = w.replace(',', '.');
         p.put(x.getKey(), w);
      }
      p.put("bauform", bauform.getText().toString().trim());
      p.put("quelle", QUELLEN[Math.max(0, quelle.getCheckedRadioButtonId() - 5000)]);
      p.put("grenze", "50");
      return Api.parameter(p);
   }

   void suchen() {
      Api api = e.api();
      String par = parameter();
      ergebnis.removeAllViews();
      ergebnis.addView(Ui.klein(this, T.k("allgemein.laden")));
      generation++;
      hintergrund(() -> api.typSuche(par), r -> {
         ergebnis.removeAllViews();
         if (Json.bool(r, "fehlt")) {
            TextView t = Ui.text(this, Json.str(r, "meldung").isEmpty() ? T.k("typsuche.mindestens_ein") : Json.str(r, "meldung"));
            t.setTextColor(Ui.GELB);
            ergebnis.addView(t);
            return;
         }
         List<Object> tr = Json.arr(r.get("treffer"));
         ergebnis.addView(Ui.titel(this, T.k("typsuche.treffer", "anzahl", (int) Json.num(r, "anzahl", tr.size()))));
         if (tr.isEmpty()) ergebnis.addView(Ui.text(this, T.k("typsuche.keine")));
         for (Object o : tr) ergebnis.addView(trefferKarte(Json.obj(o)));
         rollen.post(() -> rollen.smoothScrollTo(0, ergebnis.getTop()));
      });
   }

   View trefferKarte(Map<String, Object> t) {
      double quote = Json.num(t, "quote", 0);
      boolean exakt = Json.bool(t, "exakt");
      int farbe = exakt ? Ui.GRUEN : quote >= 75 ? Ui.BLAU : quote >= 50 ? Ui.GELB : Ui.GRAU;
      LinearLayout k = Ui.karte(this, farbe);
      LinearLayout kz = new LinearLayout(this);
      kz.setGravity(android.view.Gravity.CENTER_VERTICAL);
      TextView kopf = Ui.text(this, Json.str(t, "name"));
      kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      kz.addView(kopf, new LinearLayout.LayoutParams(0, -2, 1));
      if (exakt) kz.addView(Ui.marke(this, "✓ " + T.k("typsuche.exakt"), Ui.GRUEN));
      k.addView(kz);
      // Balken mit Trefferquote / bar with the match
      LinearLayout balken = new LinearLayout(this);
      GradientDrawable hg = new GradientDrawable();
      hg.setColor(android.graphics.Color.argb(40, 128, 128, 128));
      hg.setCornerRadius(Ui.dp(this, 4));
      balken.setBackground(hg);
      View voll = new View(this);
      GradientDrawable vg = new GradientDrawable();
      vg.setColor(farbe);
      vg.setCornerRadius(Ui.dp(this, 4));
      voll.setBackground(vg);
      balken.addView(voll, new LinearLayout.LayoutParams(0, -1, (float) Math.max(1, quote)));
      View rest = new View(this);
      balken.addView(rest, new LinearLayout.LayoutParams(0, -1, (float) Math.max(0, 100 - quote)));
      LinearLayout bz = new LinearLayout(this);
      bz.setGravity(android.view.Gravity.CENTER_VERTICAL);
      LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, Ui.dp(this, 10), 1);
      blp.setMargins(0, 0, Ui.dp(this, 8), 0);
      bz.addView(balken, blp);
      bz.addView(Ui.text(this, T.k("typsuche.trefferquote") + " " + Math.round(quote) + " %"));
      bz.setPadding(0, Ui.dp(this, 4), 0, Ui.dp(this, 4));
      k.addView(bz);
      List<String> w = new ArrayList<>();
      if (!Json.str(t, "chemie_name").isEmpty()) w.add(Json.str(t, "chemie_name"));
      if (t.get("zellen") instanceof Number) w.add(T.zellen((int) Json.num(t, "zellen", 1)));
      if (t.get("spannung_v") instanceof Number) w.add(T.zahl(Json.num(t, "spannung_v", 0), 2) + " V");
      if (t.get("kapazitaet_mah") instanceof Number) w.add(T.zahl(Json.num(t, "kapazitaet_mah", 0), 0) + " mAh");
      if (!Json.str(t, "bauform").isEmpty()) w.add(Json.str(t, "bauform"));
      if (t.get("gewicht_g") instanceof Number) w.add(T.zahl(Json.num(t, "gewicht_g", 0), 0) + " g");
      if (!Json.str(t, "hersteller").isEmpty()) w.add(Json.str(t, "hersteller"));
      k.addView(Ui.text(this, String.join(" · ", w)));
      k.addView(Ui.klein(this, "eigen".equals(Json.str(t, "quelle")) ? T.k("typsuche.eigen") : T.k("typsuche.katalog")));
      // je Merkmal / per property
      for (Object o : Json.arr(t.get("merkmale"))) {
         Map<String, Object> m = Json.obj(o);
         String name = Json.str(m, "name");
         double pk = Json.num(m, "punkte", 0);
         String text;
         int f;
         if (pk >= 0.999) { text = "✓ " + T.k("typsuche.passt", "merkmal", name); f = Ui.GRUEN; }
         else if (m.get("abweichung") instanceof Number) {
            text = "≈ " + T.k("typsuche.abweichung", "merkmal", name, "abweichung", T.zahl(Json.num(m, "abweichung", 0), 0));
            f = pk >= 0.5 ? Ui.GELB : Ui.ROT;
         } else if (pk <= 0.001) { text = "✕ " + T.k("typsuche.passt_nicht", "merkmal", name); f = Ui.ROT; }
         else { text = "≈ " + name + " " + Math.round(pk * 100) + " %"; f = Ui.GELB; }
         TextView mt = Ui.klein(this, text);
         mt.setTextColor(f);
         mt.setAlpha(1f);
         k.addView(mt);
      }
      return k;
   }
}
