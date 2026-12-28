// Mathias Akku-Werkzeug – Android-App (0.90)
// Akku-Detail wie in der Desktop-Akkuverwaltung (GET /api/v1/akkus/<nr>): Kopf mit Zustand und Einsatzort, Ladelotse-
// Knöpfe, Zustand (gemessene Kapazität in % der Nenn, Ri, Zyklen, Alter, Bewertung, Befunde, Empfehlung), kleine Kurve
// des letzten Vorgangs (Antippen eines Vorgangs zeigt dessen Kurve), Vorgänge mit Kurzergebnis, Erinnerungen,
// Einsatz (Einsatzort ändern mit Vorschlägen), Stammdaten, Etikett nachdrucken, Prüfprotokoll (PDF), Bearbeiten.
// Rechte prüft der Dienst; die App zeigt nur, was er meldet (darf_aendern, darf_drucken).
// battery detail like the desktop battery management: header, pilot buttons, condition, small curve, processes,
// reminders, place of use (change with suggestions), basic data, reprint label, test report (PDF), edit.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.MenuItem;
import android.view.View;
import android.widget.AutoCompleteTextView;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;

// Bildschirm „Akku-Detail“: lädt die Daten eines Akkus vom Dienst und baut die Abschnitte auf.
// "battery detail" screen: loads the data of one battery from the service and builds the sections.
public class AkkuActivity extends Basis {
   private String nummer;
   private LinearLayout inhalt;
   private Map<String, Object> d;                 // letzte Antwort / last answer
   private KurveView kurve;
   private TextView kurveTitel;
   private boolean alleVorgaenge;

   // Oberfläche aufbauen (Statuszeile + scrollbarer Inhalt), dann die Daten laden.
   // build the screen (status line + scrollable content), then load the data.
   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      nummer = getIntent().getStringExtra("nummer");
      if (nummer == null) nummer = "";
      LinearLayout wurzel = Ui.spalte(this);
      statuszeile = Ui.klein(this, "");
      int p = Ui.dp(this, 12);
      statuszeile.setPadding(p, Ui.dp(this, 4), p, 0);
      statuszeile.setVisibility(View.GONE);
      wurzel.addView(statuszeile);
      ScrollView sv = new ScrollView(this);
      inhalt = Ui.spalte(this);
      inhalt.setPadding(p, 0, p, Ui.dp(this, 24));
      sv.addView(inhalt);
      wurzel.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1));
      setContentView(wurzel);
      setTitle(T.k("detail.titel", "nummer", nummer));
      if (getActionBar() != null) getActionBar().setDisplayHomeAsUpEnabled(true);
      inhalt.addView(Ui.klein(this, T.k("allgemein.laden")));
      laden();
   }

   // Pfeil „zurück“ in der Titelleiste schließt den Bildschirm. / the "up" arrow in the title bar closes the screen.
   @Override
   public boolean onOptionsItemSelected(MenuItem m) {
      if (m.getItemId() == android.R.id.home) { finish(); return true; }
      return super.onOptionsItemSelected(m);
   }

   void laden() {
      Api api = e.api();
      generation++;
      hintergrund(() -> api.akkuDetail(nummer), r -> {
         d = r;
         nummer = Json.str(Json.obj(r.get("stamm")), "nummer").isEmpty() ? nummer : Json.str(Json.obj(r.get("stamm")), "nummer");
         setTitle(T.k("detail.titel", "nummer", nummer));
         aufbauen();
         status("", false);
      });
   }

   // ------------------------------------------------------------------ Aufbau / layout
   void aufbauen() {
      inhalt.removeAllViews();
      Map<String, Object> st = Json.obj(d.get("stamm")), zu = Json.obj(d.get("zustand"));
      Map<String, Object> ge = Json.obj(zu.get("gesundheit"));
      int gf = Ui.gesundheitFarbe(this, ge.get("stufe"), Json.bool(ge, "keine_daten") || zu.get("gesundheit") == null);
      // ---- Kopf / header
      LinearLayout kopf = Ui.karte(this, gf);
      TextView t = Ui.text(this, T.k("detail.titel", "nummer", nummer)
            + (Json.str(st, "bezeichnung").isEmpty() ? "" : " – " + Json.str(st, "bezeichnung")));
      Ui.schrift(t, R.dimen.schrift_wert);
      t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      kopf.addView(t);
      kopf.addView(Ui.text(this, Json.str(st, "akkutyp")));
      kopf.addView(Ui.klein(this, Json.str(st, "chemie") + " · " + T.zellen(Json.str(st, "zellen")) + " · " + T.zahl(Json.num(st, "cnenn_ah", 0), 2) + " Ah"
            + (st.get("nennspannung_v") instanceof Number ? " · " + T.zahl(Json.num(st, "nennspannung_v", 0), 1) + " V" : "")));
      LinearLayout marken = new LinearLayout(this);
      Object pz = zu.get("zustand_prozent");
      String wort = Json.str(ge, "wort").isEmpty() ? T.k("gesundheit.keine_daten") : Json.str(ge, "wort");
      marken.addView(Ui.marke(this, Ui.gesundheitSymbol(ge.get("stufe")) + " " + wort
            + (pz instanceof Number ? " · " + ((Number) pz).intValue() + " %" : ""), gf));
      if (Json.bool(st, "gast")) { marken.addView(abstand()); marken.addView(Ui.marke(this, T.k("liste.gast"), Ui.GRAU)); }
      // Mac-App 0.9.3: Flachkopf-Zelle als „FT“-Marke / 0.9.3: flat-top cell as an "FT" mark
      if (Json.bool(st, "flachkopf")) { marken.addView(abstand()); marken.addView(Ui.marke(this, T.k("flachkopf.marke"), Ui.GRAU)); }
      if (Json.bool(st, "ausgemustert")) { marken.addView(abstand()); marken.addView(Ui.marke(this, T.k("liste.ausgemustert"), Ui.ROT)); }
      LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(-2, -2);
      mlp.setMargins(0, Ui.dp(this, 6), 0, Ui.dp(this, 2));
      kopf.addView(marken, mlp);
      imGeraetZeile(kopf, d.get("im_geraet"));
      String ort = Json.str(st, "einsatzort");
      if (!ort.isEmpty()) kopf.addView(Ui.text(this, "📍 " + T.k("begriffe.einsatzort") + ": " + ort));
      if (d.get("faellig") != null) {
         Map<String, Object> f = Json.obj(d.get("faellig"));
         TextView ft = Ui.text(this, "⏰ " + Json.str(f, "aufgabe") + (Json.str(f, "text").isEmpty() ? "" : ": " + Json.str(f, "text")));
         ft.setTextColor(Ui.faelligFarbe(this, Json.str(f, "art")));
         kopf.addView(ft);
      }
      inhalt.addView(kopf);
      // ---- Ladelotse / charging pilot
      inhalt.addView(Ui.zeile(this,
            Ui.grosserKnopf(this, T.k("app_lotse.voll_machen"), Ui.GRUEN, v -> lotse("voll")),
            Ui.grosserKnopf(this, T.k("app_lotse.leer_voll"), Ui.BLAU, v -> lotse("leer_voll"))));
      inhalt.addView(Ui.knopf(this, T.k("knopf.ladelotse") + " …", v -> lotse(null)), new LinearLayout.LayoutParams(-1, -2));
      // ---- Zustand / condition
      inhalt.addView(Ui.titel(this, T.k("detail.zustand")));
      LinearLayout zk = Ui.karte(this, gf);
      if (zu.get("kapazitaet_gemessen_ah") instanceof Number) {
         zeile(zk, T.k("detail.kapazitaet_gemessen"), T.zahl(Json.num(zu, "kapazitaet_gemessen_ah", 0), 3) + " Ah"
               + (pz instanceof Number ? " – " + T.k("detail.prozent_nenn", "prozent", ((Number) pz).intValue()) : ""));
      } else {
         zeile(zk, T.k("detail.kapazitaet_gemessen"), T.k("gesundheit.keine_daten"));
      }
      if (zu.get("ri_mohm") instanceof Number) zeile(zk, T.k("detail.ri"), T.zahl(Json.num(zu, "ri_mohm", 0), 0) + " mΩ");
      zeile(zk, T.k("detail.zyklen"), String.valueOf((int) Json.num(zu, "zyklen", 0)));
      if (zu.get("alter_jahre") instanceof Number) zeile(zk, T.k("detail.alter"), alter(Json.num(zu, "alter_jahre", 0)));
      TextView bw = zeile(zk, T.k("detail.bewertung"), Ui.gesundheitSymbol(ge.get("stufe")) + " " + wort);
      bw.setTextColor(gf);
      List<Object> befunde = Json.arr(ge.get("befunde"));
      if (!befunde.isEmpty()) {
         zk.addView(Ui.klein(this, T.k("detail.befunde")));
         for (Object o : befunde) {
            Map<String, Object> bf = Json.obj(o);
            TextView x = Ui.text(this, "• " + Json.str(bf, "text"));
            x.setTextColor(Ui.gesundheitFarbe(this, bf.get("stufe"), false));
            zk.addView(x);
         }
      }
      List<Object> empf = Json.arr(ge.get("empfehlung"));
      if (!empf.isEmpty()) {
         zk.addView(Ui.klein(this, T.k("detail.empfehlung")));
         for (Object o : empf) zk.addView(Ui.text(this, "→ " + o));
      }
      List<Object> kaps = Json.arr(ge.get("kapazitaeten"));
      if (kaps.size() > 1) {
         StringBuilder kb = new StringBuilder();
         for (int i = Math.max(0, kaps.size() - 6); i < kaps.size(); i++) {
            Map<String, Object> k = Json.obj(kaps.get(i));
            if (kb.length() > 0) kb.append(" · ");
            kb.append(Json.str(k, "datum").replace('T', ' ').split(" ")[0]).append(": ").append(T.zahl(Json.num(k, "ah", 0), 2)).append(" Ah");
         }
         zk.addView(Ui.klein(this, T.k("detail.kapazitaet_gemessen") + ": " + kb));
      }
      List<Object> ri = Json.arr(ge.get("ri"));
      if (ri.size() > 1) {
         StringBuilder rb = new StringBuilder();
         for (int i = Math.max(0, ri.size() - 6); i < ri.size(); i++) {
            Map<String, Object> k = Json.obj(ri.get(i));
            if (rb.length() > 0) rb.append(" · ");
            rb.append(T.zahl(Json.num(k, "mohm", 0), 0)).append(" mΩ");
         }
         zk.addView(Ui.klein(this, T.k("detail.ri_verlauf") + ": " + rb));
      }
      inhalt.addView(zk);
      // ---- Kurve / curve
      kurveTitel = Ui.titel(this, T.k("detail.kurve"));
      inhalt.addView(kurveTitel);
      kurve = new KurveView(this);
      inhalt.addView(kurve, new LinearLayout.LayoutParams(-1, Ui.dp(this, 220)));
      if (d.get("letzter_vorgang") != null) kurveLaden(null, null);
      else kurve.setzen(null, T.k("detail.keine_kurve"));
      // ---- Vorgänge / processes
      inhalt.addView(Ui.titel(this, T.k("detail.vorgaenge")));
      List<Object> vg = Json.arr(d.get("vorgaenge"));
      if (vg.isEmpty()) inhalt.addView(Ui.klein(this, T.k("detail.keine_vorgaenge")));
      int n = 0;
      for (Object o : vg) {
         if (!alleVorgaenge && n >= 8) {
            inhalt.addView(Ui.knopf(this, T.k("knopf.mehr") + " (" + (vg.size() - n) + ")", v -> { alleVorgaenge = true; aufbauen(); }),
                  new LinearLayout.LayoutParams(-1, -2));
            break;
         }
         inhalt.addView(vorgangKarte(Json.obj(o)));
         n++;
      }
      // ---- Erinnerungen / reminders
      inhalt.addView(Ui.titel(this, T.k("detail.erinnerungen")));
      List<Object> er = Json.arr(d.get("erinnerungen"));
      if (er.isEmpty()) inhalt.addView(Ui.klein(this, T.k("detail.keine_erinnerungen")));
      for (Object o : er) {
         Map<String, Object> x = Json.obj(o);
         LinearLayout k = Ui.karte(this, Ui.faelligFarbe(this, Json.str(x, "art")));
         // Mac-App 0.9.1: Titel ohne rohes ISO-Datum – das Datum steht schon im Text („am 09.02.2027“); nur ohne
         // Text das Datum lesbar als eigene Zeile. / title without the raw ISO date (the text already holds the date).
         TextView kt = Ui.text(this, Json.str(x, "name"));
         kt.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
         k.addView(kt);
         if (!Json.str(x, "text").isEmpty()) k.addView(Ui.text(this, Json.str(x, "text")));
         else if (!Json.str(x, "faellig").isEmpty()) k.addView(Ui.text(this, Json.str(x, "faellig").replace('T', ' ')));
         if (!Json.str(x, "grund").isEmpty()) k.addView(Ui.klein(this, Json.str(x, "grund")));
         inhalt.addView(k);
      }
      // ---- Einsatz / use
      inhalt.addView(Ui.titel(this, T.k("detail.einsatz")));
      LinearLayout ek = Ui.karte(this, Ui.GRAU);
      zeile(ek, T.k("detail.einsatzort"), ort.isEmpty() ? T.k("einsatzort.kein_ort") : ort);
      if (!Json.str(d, "einsatzgeraet").isEmpty()) zeile(ek, T.k("detail.einsatzgeraet"), Json.str(d, "einsatzgeraet"));
      for (Object o : Json.arr(d.get("einsatz"))) {
         Map<String, Object> x = Json.obj(o);
         ek.addView(Ui.klein(this, "• " + Json.str(x, "geraet") + (Json.str(x, "standort").isEmpty() ? "" : " (" + Json.str(x, "standort") + ")")
               + " · " + Json.str(x, "von") + " – " + (Json.str(x, "bis").isEmpty() ? "…" : Json.str(x, "bis"))));
      }
      if (Json.bool(d, "darf_aendern")) {
         ek.addView(Ui.knopf(this, T.k("einsatzort.aendern") + " …", v -> einsatzortDialog()), new LinearLayout.LayoutParams(-1, -2));
      }
      inhalt.addView(ek);
      // ---- Stammdaten / basic data
      inhalt.addView(Ui.titel(this, T.k("detail.stammdaten")));
      LinearLayout sk = Ui.karte(this, Ui.GRAU);
      stamm(sk, "detail.akkutyp", Json.str(st, "akkutyp"));
      stamm(sk, "detail.hersteller", Json.str(st, "hersteller") + (Json.str(st, "typbez").isEmpty() ? "" : " " + Json.str(st, "typbez")));
      stamm(sk, "detail.chemie", Json.str(st, "chemie"));
      stamm(sk, "detail.zellen", Json.str(st, "zellen"));
      if (st.get("nennspannung_v") instanceof Number) stamm(sk, "detail.nennspannung", T.zahl(Json.num(st, "nennspannung_v", 0), 2) + " V");
      stamm(sk, "detail.nennkapazitaet", T.zahl(Json.num(st, "cnenn_ah", 0), 3) + " Ah");
      stamm(sk, "detail.bauform", Json.str(st, "bauform"));
      if (Json.bool(st, "flachkopf")) stamm(sk, "flachkopf.feld", T.k("flachkopf.merkmal")
            + (st.get("flachkopf_akku") == null ? " (" + T.k("flachkopf.vom_typ") + ")" : ""));
      stamm(sk, "detail.kaufdatum", Json.str(st, "kaufdatum"));
      stamm(sk, "detail.haendler", Json.str(st, "haendler") + (st.get("preis") instanceof Number ? " · "
            + T.zahl(Json.num(st, "preis", 0), 2) + " €" : ""));
      stamm(sk, "detail.herkunft", Json.str(st, "herkunft"));
      stamm(sk, "detail.besitzer", Json.str(st, "besitzer"));
      stamm(sk, "detail.angelegt", Json.str(st, "angelegt"));
      stamm(sk, "detail.notiz", Json.str(st, "notiz"));
      if (Json.bool(st, "ausgemustert")) stamm(sk, "liste.ausgemustert", Json.str(st, "ausgemustert_seit")
            + (Json.str(st, "ausgemustert_grund").isEmpty() ? "" : " – " + Json.str(st, "ausgemustert_grund")));
      inhalt.addView(sk);
      // ---- Aktionen / actions
      inhalt.addView(Ui.titel(this, T.k("app_detail.aktionen")));
      if (Json.bool(d, "darf_drucken")) {
         inhalt.addView(Ui.knopf(this, T.k("knopf.etikett_nachdrucken") + " …", v -> etikettDialog(nummer, "", 0, false)),
               new LinearLayout.LayoutParams(-1, -2));
      } else {
         inhalt.addView(Ui.klein(this, T.k("knopf.etikett_nachdrucken") + ": " + T.k("app_detail.bzw_drucken_ueber_schnittstelle", "fehlt", T.k("recht.fehlt", "recht", T.k("recht.drucken")))));
      }
      Button pdf = Ui.knopf(this, T.k("knopf.pruefprotokoll"), null);
      pdf.setOnClickListener(v -> berichtZeigen(pdf));
      inhalt.addView(pdf, new LinearLayout.LayoutParams(-1, -2));
      if (Json.bool(d, "darf_aendern")) {
         inhalt.addView(Ui.knopf(this, T.k("knopf.bearbeiten") + " …", v -> bearbeitenDialog()), new LinearLayout.LayoutParams(-1, -2));
      } else {
         inhalt.addView(Ui.klein(this, T.k("detail.kein_recht")));
      }
   }

   View abstand() {
      View v = new View(this);
      v.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(this, 6), 1));
      return v;
   }

   /** Zeile „Beschriftung: Wert“; liefert das Wertfeld. / row "label: value"; returns the value view. */
   TextView zeile(LinearLayout ziel, String titel, String wert) {
      LinearLayout z = new LinearLayout(this);
      TextView a = Ui.klein(this, titel);
      TextView b = Ui.text(this, wert);
      z.addView(a, new LinearLayout.LayoutParams(0, -2, 2));
      z.addView(b, new LinearLayout.LayoutParams(0, -2, 3));
      z.setPadding(0, Ui.dp(this, 2), 0, Ui.dp(this, 2));
      ziel.addView(z);
      return b;
   }

   void stamm(LinearLayout ziel, String schluessel, String wert) {
      if (wert == null || wert.trim().isEmpty()) return;
      zeile(ziel, T.k(schluessel), wert.trim());
   }

   // Alter als Text: ab einem Jahr in Jahren, sonst in Monaten. / age as text: in years from one year on, else in months.
   static String alter(double jahre) {
      if (jahre >= 1) return T.k("liste.jahre", "jahre", T.zahl(jahre, 1));
      return T.k("liste.monate", "monate", Math.max(0, Math.round(jahre * 12)));
   }

   void imGeraetZeile(LinearLayout ziel, Object o) {
      if (o == null) return;
      Map<String, Object> ig = Json.obj(o);
      if ("ladegeraet".equals(Json.str(ig, "art"))) {
         int code = (int) Json.num(ig, "statuscode", 1);
         TextView t = Ui.text(this, Ui.zustandSymbol(code) + " " + T.k("liste.im_ladegeraet", "ort",
               T.k("meldungstext.kanal_titel", "geraet", Json.str(ig, "geraet"), "kanal", Json.str(ig, "kanal")))
               + " – " + T.k("zustand.s" + Math.max(0, Math.min(6, code))));
         t.setTextColor(Ui.zustandFarbe(this, code));
         ziel.addView(t);
      } else if ("einsatz".equals(Json.str(ig, "art"))) {
         ziel.addView(Ui.text(this, "📍 " + T.k("liste.im_einsatzgeraet", "geraet", Json.str(ig, "geraet")
               + (Json.str(ig, "standort").isEmpty() ? "" : " (" + Json.str(ig, "standort") + ")"))
               + (Json.str(ig, "seit").isEmpty() ? "" : " · " + T.k("detail.seit", "datum", Json.str(ig, "seit")))));
      }
   }

   View vorgangKarte(Map<String, Object> v) {
      String erg = Json.str(v, "ergebnis");
      boolean schlecht = erg.toLowerCase().contains("fehler") || erg.toLowerCase().contains("error") || erg.toLowerCase().contains("abbruch");
      LinearLayout k = Ui.karte(this, schlecht ? Ui.ROT : Json.bool(v, "kurve") ? Ui.BLAU : Ui.GRAU);
      TextView kopf = Ui.text(this, Json.str(v, "programm") + " · " + Json.str(v, "start").replace('T', ' '));
      kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      k.addView(kopf);
      List<String> w = new ArrayList<>();
      if (Json.num(v, "geladen_ah", 0) > 0) w.add(T.k("detail.v_geladen") + " " + T.zahl(Json.num(v, "geladen_ah", 0), 3) + " Ah");
      if (Json.num(v, "entladen_ah", 0) > 0) w.add(T.k("detail.v_entladen") + " " + T.zahl(Json.num(v, "entladen_ah", 0), 3) + " Ah");
      if (v.get("energie_wh") instanceof Number) w.add(T.zahl(Json.num(v, "energie_wh", 0), 2) + " Wh");
      if (v.get("umax_v") instanceof Number) w.add("Umax " + T.zahl(Json.num(v, "umax_v", 0), 3) + " V");
      if (!w.isEmpty()) k.addView(Ui.text(this, String.join(" · ", w)));
      String fuss = (erg.isEmpty() ? "" : T.k("detail.v_ergebnis") + ": " + erg)
            + (Json.str(v, "ende").isEmpty() ? "" : (erg.isEmpty() ? "" : " · ") + T.k("detail.v_ende") + " " + Json.str(v, "ende").replace('T', ' '))
            + (v.get("kanal") != null ? " · " + T.k("detail.v_kanal") + " " + Json.str(v, "kanal") : "");
      if (!fuss.isEmpty()) k.addView(Ui.klein(this, fuss));
      // Mac-App 0.9.1: Hinweis „vorzeitig voll – Innenwiderstand hoch“ (vom Dienst gerechnet) / early-full hint
      if (!Json.str(v, "hinweis").isEmpty()) {
         TextView hw = Ui.klein(this, "▲ " + Json.str(v, "hinweis"));
         hw.setTextColor(Ui.GELB);
         k.addView(hw);
      }
      if (Json.bool(v, "kurve")) {
         TextView h = Ui.klein(this, T.k("app_detail.antippen_kurve_oben_zeigen"));
         h.setTextColor(Ui.BLAU);
         k.addView(h);
         Object id = v.get("id");
         String titel = Json.str(v, "programm") + " · " + Json.str(v, "start").replace('T', ' ');
         k.setOnClickListener(x -> kurveLaden(id, titel));
      }
      return k;
   }

   void kurveLaden(Object vorgang, String titel) {
      Api api = e.api();
      kurve.setzen(null, T.k("allgemein.laden"));
      if (titel != null) kurveTitel.setText(T.k("begriffe.vorgang") + ": " + titel);
      hintergrund(() -> api.akkuKurve(nummer, vorgang), r -> {
         if (!Json.bool(r, "vorhanden")) { kurve.setzen(null, T.k("detail.keine_kurve")); return; }
         List<Object> pkt = Json.arr(r.get("punkte"));
         double[][] p = new double[pkt.size()][];
         for (int i = 0; i < p.length; i++) {
            List<Object> x = Json.arr(pkt.get(i));
            p[i] = new double[]{zahl(x, 0), zahl(x, 1), zahl(x, 2)};
         }
         // Mac-App 0.9.1: Achse der API (ohne Leerlaufspitzen), sonst rechnet KurveView selbst / API axis
         double[] ax = null;
         if (r.get("achse") instanceof Map) {
            Map<String, Object> a = Json.obj(r.get("achse"));
            if (a.get("u_min") instanceof Number && a.get("u_max") instanceof Number)
               ax = new double[]{Json.num(a, "u_min", 0), Json.num(a, "u_max", 0)};
         }
         kurve.setzen(p, p.length < 2 ? T.k("detail.keine_kurve") : null, ax);
      });
   }

   static double zahl(List<Object> l, int i) {
      return i < l.size() && l.get(i) instanceof Number ? ((Number) l.get(i)).doubleValue() : 0;
   }

   void lotse(String zweck) {
      Intent i = new Intent(this, MainActivity.class).putExtra("akku", nummer)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
      if (zweck != null) i.putExtra("zweck", zweck);
      startActivity(i);
      finish();
   }

   // ------------------------------------------------------------------ Einsatzort / place of use
   void einsatzortDialog() {
      List<String> vorschlaege = new ArrayList<>();
      for (Object o : Json.arr(d.get("einsatzorte"))) vorschlaege.add(String.valueOf(o));
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, p, p, 0);
      String alt = Json.str(Json.obj(d.get("stamm")), "einsatzort");
      AutoCompleteTextView feld = vorschlagFeld(vorschlaege, alt, T.k("einsatzort.beispiel"));
      beschriftet(l, T.k("einsatzort.vorschlaege") + " ↓", feld);
      AlertDialog.Builder b = new AlertDialog.Builder(this).setTitle(T.k("einsatzort.aendern")).setView(l)
            .setNegativeButton(T.k("knopf.abbrechen"), null)
            .setPositiveButton(T.k("knopf.speichern"), (x, w) -> einsatzortSenden(feld.getText().toString().trim()));
      if (!alt.isEmpty()) b.setNeutralButton(T.k("einsatzort.entfernen"), (x, w) -> einsatzortSenden(""));
      b.show();
   }

   void einsatzortSenden(String ort) {
      if (!laufend.add("ort")) return;
      Api api = e.api();
      hintergrundDialog(() -> {
         try { return api.einsatzortSetzen(nummer, ort); }
         finally { ui.post(() -> laufend.remove("ort")); }
      }, r -> {
         Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_SHORT).show();
         laden();
      }, T.k("app_detail.nicht_gespeichert"));
   }

   // ------------------------------------------------------------------ Bearbeiten / edit
   void bearbeitenDialog() {
      Map<String, Object> st = Json.obj(d.get("stamm"));
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, 0, p, 0);
      EditText bez = Ui.feld(this, "", Json.str(st, "bezeichnung"), false);
      beschriftet(l, T.k("liste.name"), bez);
      EditText herkunft = Ui.feld(this, "", Json.str(st, "herkunft"), false);
      beschriftet(l, T.k("detail.herkunft"), herkunft);
      EditText kauf = Ui.feld(this, T.k("app_anlegen.jjjj_mm_tt"), Json.str(st, "kaufdatum"), false);
      LinearLayout kz = new LinearLayout(this);
      kz.addView(kauf, new LinearLayout.LayoutParams(0, -2, 2));
      kz.addView(Ui.knopf(this, T.k("app_anlegen.datum"), v -> datumWaehlen(kauf)), new LinearLayout.LayoutParams(0, -2, 1));
      beschriftet(l, T.k("detail.kaufdatum"), kz);
      EditText haendler = Ui.feld(this, "", Json.str(st, "haendler"), false);
      beschriftet(l, T.k("detail.haendler"), haendler);
      EditText preis = Ui.feld(this, "0,00", st.get("preis") instanceof Number ? T.zahl(Json.num(st, "preis", 0), 2) : "", false);
      preis.setInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
      preis.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      beschriftet(l, T.k("app_detail.preis"), preis);
      // Mac-App 0.9.3: Flachkopf – wie Akkutyp / ja / nein / 0.9.3: flat top – like type / yes / no
      android.widget.Spinner fk = new android.widget.Spinner(this);
      List<String> fkNamen = new ArrayList<>();
      fkNamen.add(T.k("flachkopf.erben", "wert", T.k(Json.bool(st, "flachkopf_typ") ? "flachkopf.ja" : "flachkopf.nein")));
      fkNamen.add(T.k("flachkopf.ja"));
      fkNamen.add(T.k("flachkopf.nein"));
      android.widget.ArrayAdapter<String> fka = new android.widget.ArrayAdapter<>(this, android.R.layout.simple_spinner_item, fkNamen);
      fka.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      fk.setAdapter(fka);
      Object fkAlt = st.get("flachkopf_akku");
      fk.setSelection(fkAlt instanceof Number ? (((Number) fkAlt).intValue() == 1 ? 1 : 2) : 0);
      beschriftet(l, T.k("flachkopf.feld"), fk);
      l.addView(Ui.klein(this, T.k("flachkopf.akku_tip")));
      EditText notiz = Ui.feld(this, "", Json.str(st, "notiz"), false);
      notiz.setSingleLine(false);
      notiz.setMinLines(2);
      beschriftet(l, T.k("detail.notiz"), notiz);
      TextView fehlerText = Ui.text(this, "");
      fehlerText.setTextColor(Ui.ROT);
      l.addView(fehlerText);
      ScrollView sv = new ScrollView(this);
      sv.addView(l);
      AlertDialog dlg = new AlertDialog.Builder(this).setTitle(T.k("detail.bearbeiten_titel", "nummer", nummer)).setView(sv)
            .setNegativeButton(T.k("knopf.abbrechen"), null)
            .setPositiveButton(T.k("knopf.speichern"), null).create();
      dlg.setOnShowListener(x -> {
         Button ok = dlg.getButton(AlertDialog.BUTTON_POSITIVE);
         ok.setOnClickListener(v -> {
            String k = kauf.getText().toString().trim();
            if (!k.isEmpty() && !k.matches("\\d{4}-\\d{2}-\\d{2}")) {
               fehlerText.setText(T.k("app_detail.kaufdatum_als_jjjj_mm"));
               return;
            }
            Map<String, Object> daten = Json.map("bezeichnung", bez.getText().toString().trim(),
                  "herkunft", herkunft.getText().toString().trim(), "kaufdatum", k,
                  "haendler", haendler.getText().toString().trim(), "notiz", notiz.getText().toString().trim(),
                  "flachkopf", new String[] {"", "1", "0"}[Math.max(0, fk.getSelectedItemPosition())]);
            String pr = preis.getText().toString().trim().replace(',', '.');
            if (!pr.isEmpty()) {
               try { daten.put("preis", Double.parseDouble(pr)); }
               catch (NumberFormatException nf) { fehlerText.setText(T.k("app_detail.preis_ist_keine_zahl")); return; }
            }
            if (!laufend.add("bearbeiten")) return;
            ok.setEnabled(false);
            Api api = e.api();
            netz.execute(() -> {
               String f = null;
               Map<String, Object> r = null;
               try { r = api.akkuBearbeiten(nummer, daten); } catch (Exception ex) { f = fehlerText(ex); }
               final String ff = f;
               final Map<String, Object> rr = r;
               ui.post(() -> {
                  laufend.remove("bearbeiten");
                  ok.setEnabled(true);
                  if (isFinishing()) return;
                  if (ff != null) { fehlerText.setText(ff); return; }
                  dlg.dismiss();
                  Toast.makeText(this, Json.str(rr, "meldung"), Toast.LENGTH_SHORT).show();
                  laden();
               });
            });
         });
      });
      dlg.show();
   }

   // ------------------------------------------------------------------ Prüfprotokoll / test report
   /** PDF holen, im App-Cache ablegen und über den eigenen Inhaltsanbieter (content://) einem PDF-Betrachter geben.
    *  fetch the PDF, keep it in the app cache and hand it to a PDF viewer via the own content provider. */
   void berichtZeigen(Button knopf) {
      if (!laufend.add("pdf")) return;
      knopf.setEnabled(false);
      status(T.k("app_detail.pruefprotokoll_wird_erstellt"), false);
      Api api = e.api();
      final String nr = nummer;
      hintergrundDialog(() -> {
         try {
            byte[] pdf = api.akkuBericht(nr);
            File ordner = new File(getCacheDir(), PdfAnbieter.ORDNER);
            ordner.mkdirs();
            File[] alt = ordner.listFiles();
            if (alt != null) for (File f : alt) f.delete();            // nur das jüngste behalten / keep the latest only
            File f = new File(ordner, PdfAnbieter.dateiname(nr));
            try (FileOutputStream o = new FileOutputStream(f)) { o.write(pdf); }
            return f;
         } finally {
            ui.post(() -> { laufend.remove("pdf"); knopf.setEnabled(true); status("", false); });
         }
      }, f -> {
         Uri u = PdfAnbieter.uri(f.getName());
         Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(u, "application/pdf")
               .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
         try {
            startActivity(i);
         } catch (ActivityNotFoundException x) {
            // kein Betrachter: zum Teilen anbieten (z. B. Drive, Mail, Dateien) / no viewer: offer to share
            Intent s = new Intent(Intent.ACTION_SEND).setType("application/pdf").putExtra(Intent.EXTRA_STREAM, u)
                  .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try {
               startActivity(Intent.createChooser(s, T.k("knopf.pruefprotokoll")));
            } catch (ActivityNotFoundException y) {
               hinweis(T.k("knopf.pruefprotokoll"), T.k("app_detail.diesem_handy_ist_kein"));
            }
         }
      }, T.k("app_detail.pruefprotokoll_nicht_moeglich"));
   }
}
