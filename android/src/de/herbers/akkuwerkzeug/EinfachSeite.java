// Mathias Akku-Werkzeug – Android-App (Mac-App 0.9.3): vereinfachte Oberfläche für die Rolle „Einfach“.
// Ladelotse groß in drei Schritten (Akku scannen – DataMatrix-Kamera oder Nummer → Akku in Kanal X einlegen → Start
// mit dem Programm des Lotsen), Kanalkacheln mit Ampel (Farbe UND Symbol UND Text), „Akku herausgenommen“, Etikett
// drucken, eigene Vorgänge abbrechen. Texte und Ampel kommen vom Dienst (einfach/stand, einfach/vorschlag) – dieselben
// wie auf der Webseite /einfach. Alles andere lehnt der Dienst für diese Rolle ab (403).
// Android app (Mac app 0.9.3): simplified interface for the role "Simple": big pilot in three steps, channel tiles
// with a traffic light (colour AND symbol AND text), "battery removed", print label, abort own processes. Texts and
// traffic light come from the service – the same as on the web page /einfach. Everything else is refused (403).
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.AlertDialog;
import android.graphics.Typeface;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;
import java.util.Map;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;
import de.herbers.akkuwerkzeug.kern.Rolle;

/** Startseite der Rolle „Einfach“ im Hauptfenster (Reiter „einfach“). / start page of the role "Simple". */
final class EinfachSeite {
   private final MainActivity a;
   private LinearLayout kacheln, plaene, schritt2;
   private TextView akkuText, kanalText, kanalInfo, ergebnis, steuernAus, schritt3, fkText;
   private EditText feld;
   private Button startKnopf, wartenKnopf, etikettKnopf;
   private Map<String, Object> vorschlag;
   private String akku = "";
   private boolean drucken;

   EinfachSeite(MainActivity a) { this.a = a; }

   /** Seite in den Inhaltsbereich bauen; akkuVorgabe (aus einer Benachrichtigung) gleich suchen.
    *  build the page into the content area; look up akkuVorgabe (from a notification) right away. */
   void aufbauen(LinearLayout inhalt, String akkuVorgabe) {
      inhalt.addView(Ui.titel(a, T.k("w_einfach.titel")));
      steuernAus = Ui.text(a, "");
      steuernAus.setTextColor(Ui.ROT);
      steuernAus.setVisibility(View.GONE);
      inhalt.addView(steuernAus);

      // 1. Akku scannen / scan battery
      LinearLayout k = Ui.karte(a, Ui.BLAU);
      k.addView(Ui.titel(a, T.k("w_einfach.schritt1")));
      feld = Ui.feld(a, T.k("w_einfach.scan_platzhalter"), "", false);
      Ui.schrift(feld, R.dimen.schrift_gross);
      feld.setMinHeight(Ui.dp(a, 64));
      feld.setImeOptions(EditorInfo.IME_ACTION_GO);
      feld.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
      feld.setOnEditorActionListener((v, id, ev) -> { suchen(); return true; });
      k.addView(feld, new LinearLayout.LayoutParams(-1, -2));
      Button kamera = Ui.grosserKnopf(a, "\u25a3 " + T.k("w_einfach.kamera"), Ui.BLAU, v -> a.scannen(MainActivity.SCAN_EINFACH));
      kamera.setContentDescription(T.k("w_einfach.kamera") + " – " + T.k("w_einfach.kamera_hinweis"));
      k.addView(Ui.zeile(a, kamera, Ui.grosserKnopf(a, T.k("w_einfach.weiter"), Ui.BLAU, v -> suchen())));
      akkuText = Ui.text(a, "");
      k.addView(akkuText);

      // 2. einlegen, 3. Start / insert, start
      schritt2 = Ui.spalte(a);
      schritt2.setVisibility(View.GONE);
      schritt2.addView(Ui.titel(a, T.k("w_einfach.schritt2")));
      kanalText = Ui.text(a, "");
      Ui.schrift(kanalText, R.dimen.schrift_gross);
      kanalText.setTypeface(Typeface.DEFAULT_BOLD);
      schritt2.addView(kanalText);
      // 0.9.3: Flachkopf-Hinweis beim Einlegen (nur bei Flachkopf-Akkus sichtbar)
      // 0.9.3: flat-top hint when inserting (visible for flat-top batteries only)
      fkText = Ui.text(a, "");
      Ui.schrift(fkText, R.dimen.schrift_gross);
      fkText.setTextColor(Ui.GELB);
      fkText.setVisibility(View.GONE);
      schritt2.addView(fkText);
      kanalInfo = Ui.klein(a, "");
      schritt2.addView(kanalInfo);
      schritt3 = Ui.titel(a, T.k("w_einfach.schritt3"));
      schritt2.addView(schritt3);
      startKnopf = Ui.grosserKnopf(a, "\u25b6 " + T.k("w_einfach.start"), Ui.GRUEN, v -> starten());
      schritt2.addView(startKnopf, new LinearLayout.LayoutParams(-1, -2));
      wartenKnopf = Ui.grosserKnopf(a, T.k("w_einfach.warten"), Ui.BLAU, v -> warten());
      schritt2.addView(wartenKnopf, new LinearLayout.LayoutParams(-1, -2));
      schritt2.addView(Ui.knopf(a, T.k("w_einfach.neu"), v -> neu()), new LinearLayout.LayoutParams(-1, -2));
      k.addView(schritt2);
      ergebnis = Ui.text(a, "");
      Ui.schrift(ergebnis, R.dimen.schrift_gross);
      ergebnis.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
      k.addView(ergebnis);
      inhalt.addView(k);

      // Kanalkacheln / channel tiles
      inhalt.addView(Ui.titel(a, T.k("w_einfach.kanaele")));
      kacheln = Ui.spalte(a);
      kacheln.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
      inhalt.addView(kacheln);
      etikettKnopf = Ui.grosserKnopf(a, "\ud83c\udff7 " + T.k("w_einfach.etikett"), Ui.BLAU, v -> etikett(null));
      etikettKnopf.setVisibility(View.GONE);
      inhalt.addView(etikettKnopf, new LinearLayout.LayoutParams(-1, -2));
      inhalt.addView(Ui.titel(a, T.k("w_einfach.meine")));
      plaene = Ui.spalte(a);
      inhalt.addView(plaene);
      laden();
      if (akkuVorgabe != null && !akkuVorgabe.isEmpty()) gescannt(akkuVorgabe);
   }

   /** Kacheln und eigene Pläne neu holen (Takt alle 3 s). / refetch tiles and own plans (every 3 s). */
   void laden() {
      Api api = a.e.api();
      a.hintergrund(api::einfachStand, this::zeigen);
   }

   /** Farbe der Ampel aus gestaltung.toml (über die Grundfarben der App). / traffic-light colour. */
   static int farbe(String ampel) {
      switch (Rolle.farbe(ampel)) {
         case "warnung": return Ui.GELB;
         case "gut": return Ui.GRUEN;
         case "fehler": return Ui.ROT;
         default: return Ui.GRAU;
      }
   }

   /** Antwort von einfach/stand anzeigen. / show the answer of einfach/stand. */
   void zeigen(Map<String, Object> d) {
      boolean steuern = Json.bool(d, "steuern");
      steuernAus.setText(Json.str(d, "steuern_hinweis"));
      steuernAus.setVisibility(steuern ? View.GONE : View.VISIBLE);
      drucken = Json.bool(d, "drucken");
      etikettKnopf.setVisibility(drucken ? View.VISIBLE : View.GONE);
      kacheln.removeAllViews();
      List<Object> l = Json.arr(d.get("kacheln"));
      if (l.isEmpty()) kacheln.addView(Ui.text(a, T.k("w_einfach.keine_geraete")));
      for (Object o : l) kacheln.addView(kachel(Json.obj(o)));
      plaene.removeAllViews();
      List<Object> pl = Json.arr(d.get("plaene"));
      if (pl.isEmpty()) plaene.addView(Ui.klein(a, T.k("w_einfach.keine")));
      for (Object o : pl) plaene.addView(plan(Json.obj(o)));
   }

   /** Eine Kanalkachel: Titel, Ampel mit Symbol und Text, Akku, Handlungsanweisung, Zusatzhinweis aus dem Kanal
    *  (z. B. Flachkopf-Zelle), Knöpfe „Akku herausgenommen“ und Etikett.
    *  one channel tile: title, traffic light with symbol and text, battery, instruction, extra hint, buttons. */
   View kachel(Map<String, Object> k) {
      String ampel = Json.str(k, "ampel");
      int f = farbe(ampel);
      LinearLayout c = Ui.karte(a, f);
      c.addView(Ui.klein(a, Json.str(k, "titel")));
      TextView amp = Ui.titel(a, Json.str(k, "symbol") + "  " + Json.str(k, "text"));
      amp.setPadding(0, 0, 0, 0);
      c.addView(amp);
      String nr = Json.str(k, "akku");
      if (!nr.isEmpty()) c.addView(Ui.klein(a, T.k("detail.titel", "nummer", nr)));
      String anw = Json.str(k, "anweisung");
      if (!anw.isEmpty() && !"frei".equals(ampel)) c.addView(Ui.text(a, anw));
      String hinweis = Json.str(k, "hinweis");
      if (!hinweis.isEmpty()) {
         TextView h = Ui.text(a, T.k("w_einfach.hinweis", "text", hinweis));
         h.setTypeface(Typeface.DEFAULT_BOLD);
         c.addView(h);
      }
      String gid = Json.str(k, "gid");
      int kanal = (int) Json.num(k, "kanal", 0);
      if (Json.bool(k, "quittieren"))
         c.addView(Ui.grosserKnopf(a, "\u2714 " + T.k("w_einfach.herausgenommen"), f, v -> quittieren(gid, kanal)),
               new LinearLayout.LayoutParams(-1, -2));
      if (!nr.isEmpty() && drucken && "fertig".equals(ampel))
         c.addView(Ui.knopf(a, "\ud83c\udff7 " + T.k("w_einfach.etikett"), v -> etikett(nr)));
      c.setContentDescription(Json.str(k, "titel") + ": " + Json.str(k, "text") + ". " + anw);
      return c;
   }

   /** Eigener Plan mit Zustand als Satz, Schritt am Ladegerät und „Abbrechen“. / own plan with state and abort. */
   View plan(Map<String, Object> p) {
      LinearLayout z = Ui.spalte(a);
      String nr = Json.str(p, "nummer");
      String t = T.k("detail.titel", "nummer", nr) + " · " + Json.str(p, "status_text");
      if (Json.bool(p, "am_geraet") && !Json.str(p, "am_geraet_text").isEmpty())
         t += "\n\u270b " + Json.str(p, "am_geraet_text");
      z.addView(Ui.text(a, t));
      String zustand = Json.str(p, "zustand");
      z.addView(Ui.knopf(a, T.k("w_einfach.abbrechen"), v ->
            new AlertDialog.Builder(a).setMessage(T.k("w_einfach.abbrechen_frage", "akku", nr))
                  .setPositiveButton(T.k("w_einfach.abbrechen"), (dd, w) -> abbrechen(nr, "laeuft".equals(zustand)))
                  .setNegativeButton(T.k("knopf.zurueck"), null).show()));
      return z;
   }

   /** Ergebnis eines Scans (DataMatrix-Kamera) übernehmen. / take over a scan result. */
   void gescannt(String text) {
      feld.setText(text);
      suchen();
   }

   /** Schritt 1 → 2: Akku beim Dienst auflösen und den Kanal mit dem Programm des Lotsen holen.
    *  step 1 → 2: resolve the battery at the service and fetch the channel with the pilot's program. */
   void suchen() {
      String tx = feld.getText().toString().trim();
      ergebnis("", true);
      schritt2.setVisibility(View.GONE);
      vorschlag = null;
      akku = "";
      akkuText.setTextColor(Ui.GRAU);
      if (tx.isEmpty()) { akkuText.setText(T.k("einfach.scan_leer")); return; }
      Api api = a.e.api();
      a.hintergrund(() -> api.einfachVorschlag(tx), v -> {
         vorschlag = v;
         akku = Json.str(v, "akku");
         String bez = Json.str(v, "bezeichnung");
         akkuText.setText(T.k("detail.titel", "nummer", akku) + (bez.isEmpty() ? "" : " – " + bez));
         akkuText.setTextColor(kanalInfo.getCurrentTextColor());
         schritt2.setVisibility(View.VISIBLE);
         kanalText.setText(Json.str(v, "meldung"));
         Map<String, Object> kn = Json.obj(v.get("kanal"));
         boolean mitKanal = !kn.isEmpty();
         String fk = Json.str(v, "flachkopf_hinweis");
         fkText.setText(fk.isEmpty() ? "" : T.k("w_einfach.hinweis", "text", fk));
         fkText.setVisibility(mitKanal && !fk.isEmpty() ? View.VISIBLE : View.GONE);
         String info = mitKanal ? T.k("w_einfach.programm", "programm", Json.str(kn, "programm_name"),
               "dauer", Json.str(kn, "dauer_text").isEmpty() ? "–" : Json.str(kn, "dauer_text")) : "";
         if (!Json.str(v, "einstellen_hinweis").isEmpty())
            info += (info.isEmpty() ? "" : " · ") + T.k("w_einfach.am_geraet", "text", Json.str(v, "einstellen_hinweis"));
         kanalInfo.setText(info);
         schritt3.setVisibility(mitKanal ? View.VISIBLE : View.GONE);
         startKnopf.setVisibility(mitKanal ? View.VISIBLE : View.GONE);
         wartenKnopf.setVisibility(Json.obj(v.get("warten")).isEmpty() ? View.GONE : View.VISIBLE);
      }, akkuText);
   }

   /** Schritt 3: Start (Dienst prüft die Spannung; Fehler mit Handlungsanweisung). / step 3: start. */
   void starten() {
      Map<String, Object> kn = vorschlag == null ? null : Json.obj(vorschlag.get("kanal"));
      if (kn == null || kn.isEmpty() || !a.laufend.add("einfach:start")) return;
      String gid = Json.str(kn, "gid"), nr = akku;
      int kanal = (int) Json.num(kn, "kanal", 0);
      Api api = a.e.api();
      a.hintergrund(() -> {
         try { return api.einfachStart(nr, gid, kanal); }
         finally { a.ui.post(() -> a.laufend.remove("einfach:start")); }
      }, r -> {
         ergebnis(T.k("w_einfach.gestartet"), true);
         schritt2.setVisibility(View.GONE);
         feld.setText("");
         laden();
      }, ergebnis);
   }

   /** Kein freier Kanal: merken und unter „Meine Vorgänge“ melden, wenn frei. / no free channel: wait. */
   void warten() {
      Map<String, Object> w = vorschlag == null ? null : Json.obj(vorschlag.get("warten"));
      if (w == null || w.isEmpty()) return;
      Api api = a.e.api();
      String nr = akku, titel = Json.str(w, "titel");
      a.hintergrund(() -> api.lotseWarten(nr, Json.str(w, "zweck").isEmpty() ? "voll" : Json.str(w, "zweck"),
            Json.str(w, "gid"), (int) Json.num(w, "kanal", 0)), r -> {
         ergebnis(T.k("w_einfach.warten_ok", "titel", titel), true);
         schritt2.setVisibility(View.GONE);
         laden();
      }, ergebnis);
   }

   /** Neuer Akku: Eingabe leeren. / other battery: clear the input. */
   void neu() {
      vorschlag = null;
      akku = "";
      feld.setText("");
      akkuText.setText("");
      ergebnis("", true);
      schritt2.setVisibility(View.GONE);
      feld.requestFocus();
   }

   /** „Akku herausgenommen“ an den Dienst. / send "battery removed". */
   void quittieren(String gid, int kanal) {
      if (!a.laufend.add("einfach:q:" + gid + kanal)) return;
      Api api = a.e.api();
      a.hintergrundDialog(() -> {
         try { return api.einfachQuittieren(gid, kanal); }
         finally { a.ui.post(() -> a.laufend.remove("einfach:q:" + gid + kanal)); }
      }, r -> laden(), T.k("w_einfach.herausgenommen"));
   }

   /** Eigenen Vorgang abbrechen (läuft er, wird der Kanal gestoppt). / abort the own process (stops a running channel). */
   void abbrechen(String nr, boolean stoppen) {
      Api api = a.e.api();
      a.hintergrundDialog(() -> api.lotseAbbrechen(nr, stoppen), r -> {
         a.hinweis(T.k("w_einfach.abbrechen"), Json.str(r, "meldung"));
         laden();
      }, T.k("w_einfach.abbrechen"));
   }

   /** Etikett drucken: für den angegebenen bzw. zuletzt gescannten Akku, sonst nach der Nummer fragen.
    *  print a label: for the given or last scanned battery, otherwise ask for the number. */
   void etikett(String nr) {
      if (nr == null) nr = akku;
      if (nr != null && !nr.isEmpty()) { a.etikettDialog(nr, null, 0, true); return; }
      EditText f = Ui.feld(a, T.k("w_einfach.scan_platzhalter"), "", false);
      new AlertDialog.Builder(a).setTitle(T.k("w_einfach.etikett")).setMessage(T.k("w_einfach.etikett_frage")).setView(f)
            .setPositiveButton(T.k("w_einfach.etikett"), (d, w) -> {
               String t = f.getText().toString().trim();
               if (!t.isEmpty()) a.etikettDialog(t, null, 0, true);
            })
            .setNegativeButton(T.k("knopf.abbrechen"), null).show();
   }

   /** Ergebnis groß unter dem Lotsen zeigen (grün = gut, rot = Problem). / show the result big (green/red). */
   void ergebnis(String t, boolean gut) {
      ergebnis.setText(t);
      ergebnis.setTextColor(gut ? Ui.GRUEN : Ui.ROT);
      ergebnis.setVisibility(t.isEmpty() ? View.GONE : View.VISIBLE);
   }
}
