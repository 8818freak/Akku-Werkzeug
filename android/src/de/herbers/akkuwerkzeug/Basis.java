// Mathias Akku-Werkzeug – Android-App (0.90)
// Gemeinsame Grundlage der Fenster (Hauptfenster, Akku-Detail, Akkutyp-Suche): Netzaufgaben im Hintergrund, Fehler
// sichtbar, Doppeltipp-Schutz, Etikett drucken mit Druckerwahl, Datumswahl. Vorher steckte das im Hauptfenster.
// common base of the windows (main window, battery detail, type search): background network tasks, visible errors,
// double-tap guard, label printing with printer choice, date picker. Previously part of the main window.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;

/** Grundklasse aller Fenster der App: Einstellungen, Netz-Hintergrundaufgaben, Statuszeile und Druckdialoge.
 *  Base class of all app windows: settings, background network tasks, status line and print dialogs. */
public abstract class Basis extends Activity {
   protected Einstellungen e;
   protected final Handler ui = new Handler(Looper.getMainLooper());
   protected final ExecutorService netz = Executors.newFixedThreadPool(2);
   protected int generation;                       // verwirft Antworten für alte Seiten / drops stale responses
   protected TextView statuszeile;
   protected final java.util.Set<String> laufend = new java.util.HashSet<>();   // Doppeltipp-Schutz / double-tap guard

   interface Aufgabe<R> { R tun() throws Exception; }
   interface Fertig<R> { void mit(R r); }

   /** Oberflächen-Helfer und Einstellungen für das Fenster vorbereiten. / prepare UI helpers and settings for the window. */
   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      Ui.init(this);
      e = new Einstellungen(this);
   }

   /** Laufende Netzaufgaben abbrechen, wenn das Fenster schließt. / cancel running network tasks when the window closes. */
   @Override
   protected void onDestroy() {
      netz.shutdownNow();
      super.onDestroy();
   }

   /** Aufgabe im Netz-Thread ausführen, Ergebnis im UI-Thread abliefern. Die Generation verwirft Antworten, wenn
    *  inzwischen eine andere Seite gezeigt wird.
    *  Run a task on the network thread and deliver the result on the UI thread. The generation drops responses
    *  if another page is shown by then. */
   <R> void hintergrund(Aufgabe<R> a, Fertig<R> f) {
      final int gen = generation;
      netz.execute(() -> {
         try {
            R r = a.tun();
            ui.post(() -> { if (gen == generation && !isFinishing()) f.mit(r); });
         } catch (Exception x) {
            ui.post(() -> { if (gen == generation && !isFinishing()) fehler(x); });
         }
      });
   }

   /** Wie hintergrund(), Fehler aber zusätzlich in ein Textfeld (neben dem Knopf). / errors also into a text view. */
   <R> void hintergrund(Aufgabe<R> a, Fertig<R> f, TextView fehlerZiel) {
      final int gen = generation;
      netz.execute(() -> {
         try {
            R r = a.tun();
            ui.post(() -> { if (gen == generation && !isFinishing()) f.mit(r); });
         } catch (Exception x) {
            ui.post(() -> {
               if (gen != generation || isFinishing()) return;
               fehlerZiel.setText(fehlerText(x));
               fehlerZiel.setTextColor(Ui.ROT);
               fehler(x);
            });
         }
      });
   }

   /** Wie hintergrund(), Fehler (z. B. 403) aber als Dialog mit dem Text des Dienstes; läuft auch nach Seitenwechsel
    *  weiter. / like hintergrund(), errors as a dialog with the service's text; survives page changes. */
   <R> void hintergrundDialog(Aufgabe<R> a, Fertig<R> f, String titel) {
      netz.execute(() -> {
         try {
            R r = a.tun();
            ui.post(() -> { if (!isFinishing()) f.mit(r); });
         } catch (Exception x) {
            String t = fehlerText(x);
            ui.post(() -> {
               if (isFinishing()) return;
               new AlertDialog.Builder(this).setTitle(titel).setMessage(t)
                     .setPositiveButton(T.k("knopf.ok"), null).show();
            });
         }
      });
   }

   /** Verständlicher Fehlertext (401, nicht erreichbar, sonst Text des Dienstes). / understandable error text. */
   String fehlerText(Exception x) {
      String t = x.getMessage();
      if (x instanceof Api.Fehler && ((Api.Fehler) x).code == 401) {
         t = T.k("app_allgemein.nicht_angemeldet_anmeldung_abgelaufe");
      } else if (x instanceof java.net.ConnectException || x instanceof java.net.SocketTimeoutException
            || x instanceof java.net.UnknownHostException) {
         t = T.k("app_allgemein.akku_werkzeug_nicht_erreichbar",
               "adresse", e.adresse());
      }
      return t == null ? x.toString() : t;
   }

   /** Fehler in der Statuszeile zeigen. / show an error in the status line. */
   void fehler(Exception x) {
      status(fehlerText(x), true);
   }

   /** Text in der Statuszeile zeigen (leer = ausblenden); ohne Statuszeile Fehler als Toast.
    *  Show text in the status line (empty = hide); without a status line errors become a toast. */
   void status(String t, boolean fehler) {
      if (statuszeile == null) {
         if (fehler && !t.isEmpty()) Toast.makeText(this, t, Toast.LENGTH_LONG).show();
         return;
      }
      statuszeile.setText(t);
      statuszeile.setTextColor(fehler ? Ui.ROT : Color.GRAY);
      statuszeile.setVisibility(t.isEmpty() ? View.GONE : View.VISIBLE);
   }

   void hinweis(String titel, String text) {
      new AlertDialog.Builder(this).setTitle(titel).setMessage(text).setPositiveButton(T.k("knopf.ok"), null).show();
   }

   // ------------------------------------------------------------------ Formular-Helfer / form helpers
   /** Beschriftung über einem Feld (der Hinweis im Feld verschwindet beim Tippen). / label above a field. */
   void beschriftet(LinearLayout ziel, String titel, View feld) {
      TextView t = Ui.klein(this, titel);
      t.setPadding(0, Ui.dp(this, 8), 0, 0);
      ziel.addView(t);
      ziel.addView(feld, new LinearLayout.LayoutParams(-1, -2));
   }

   /** Datumswahl öffnen (vorbelegt mit dem Feldinhalt JJJJ-MM-TT) und das Ergebnis ins Feld schreiben.
    *  Open a date picker (preset from the field's YYYY-MM-DD) and write the result into the field. */
   void datumWaehlen(EditText feld) {
      java.util.Calendar c = java.util.Calendar.getInstance();
      String t = feld.getText().toString().trim();
      if (t.matches("\\d{4}-\\d{2}-\\d{2}")) {
         c.set(Integer.parseInt(t.substring(0, 4)), Integer.parseInt(t.substring(5, 7)) - 1, Integer.parseInt(t.substring(8)));
      }
      new android.app.DatePickerDialog(this, (dp, j, m, tag) ->
            feld.setText(String.format(java.util.Locale.ROOT, "%04d-%02d-%02d", j, m + 1, tag)),
            c.get(java.util.Calendar.YEAR), c.get(java.util.Calendar.MONTH), c.get(java.util.Calendar.DAY_OF_MONTH)).show();
   }

   /** Feldinhalt nur dann in die Daten übernehmen, wenn er nicht leer ist. / put the field value only if not empty. */
   static void wennNichtLeer(Map<String, Object> d, String k, EditText f) {
      String s = f.getText().toString().trim();
      if (!s.isEmpty()) d.put(k, s);
   }

   /** Auswahlliste mit Texten. / spinner with texts. */
   Spinner auswahl(List<String> texte, int gewaehlt) {
      Spinner s = new Spinner(this);
      ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, texte);
      ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      s.setAdapter(ad);
      if (gewaehlt >= 0 && gewaehlt < texte.size()) s.setSelection(gewaehlt);
      return s;
   }

   /** Eingabefeld mit Vorschlägen (antippen zeigt sie). / input field with suggestions (tap shows them). */
   android.widget.AutoCompleteTextView vorschlagFeld(List<String> vorschlaege, String wert, String hinweis) {
      android.widget.AutoCompleteTextView f = new android.widget.AutoCompleteTextView(this);
      f.setSingleLine(true);
      f.setText(wert == null ? "" : wert);
      f.setHint(hinweis);
      f.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_dropdown_item_1line, vorschlaege));
      f.setThreshold(1);
      f.setOnClickListener(v -> f.showDropDown());
      f.setOnFocusChangeListener((v, fo) -> { if (fo && f.getWindowToken() != null) f.post(f::showDropDown); });
      return f;
   }

   // ------------------------------------------------------------------ Etiketten / labels (App 0.88, 0.90 nachdrucken)
   static final String[] UNGERADE = {"doppelt", "sammeln", "leer"};

   /** Index des vorgeschlagenen Druckers (Mac-App 0.9.2): der bewußt gewählte, sonst der Etikettendrucker des
    *  Programms (Feld "etikettendrucker" vom Rechner), sonst Standard, sonst erster Dymo, sonst der erste.
    *  preferred printer index: the deliberately chosen one, else the program's label printer, else default. */
   static int druckerVorschlag(List<Object> liste, String gemerkt) {
      if (gemerkt != null && !gemerkt.isEmpty())
         for (int i = 0; i < liste.size(); i++) if (gemerkt.equals(Json.str(Json.obj(liste.get(i)), "name"))) return i;
      for (int i = 0; i < liste.size(); i++) if (Json.bool(Json.obj(liste.get(i)), "etikettendrucker")) return i;
      for (int i = 0; i < liste.size(); i++) if (Json.bool(Json.obj(liste.get(i)), "standard")) return i;
      for (int i = 0; i < liste.size(); i++) if (Json.bool(Json.obj(liste.get(i)), "dymo")) return i;
      return 0;
   }

   /** Auswahlliste der Drucker, Standarddrucker markiert und vorgewählt. / printer spinner, default marked and preselected. */
   Spinner druckerWahl(List<Object> liste) {
      List<String> namen = new ArrayList<>();
      for (Object o : liste) {
         Map<String, Object> d = Json.obj(o);
         namen.add(Json.str(d, "name") + (Json.bool(d, "standard") ? T.k("app_allgemein.standard") : ""));
      }
      int v = druckerVorschlag(liste, e.etikettendrucker());
      Spinner s = auswahl(namen, v);
      s.setTag(v);                                  // Vorwahl merken / remember the preselection
      return s;
   }

   /** Mac-App 0.9.2: gewählten Drucker liefern und nur merken, wenn der Nutzer bewußt umgewählt hat.
    *  0.9.2: return the chosen printer and remember it only if the user deliberately changed it. */
   String druckerGewaehlt(Spinner s, List<Object> liste) {
      int i = s.getSelectedItemPosition();
      String name = Json.str(Json.obj(liste.get(i)), "name");
      if (s.getTag() instanceof Integer && (Integer) s.getTag() != i) e.etikettendrucker(name);
      return name;
   }

   /** Etikett drucken bzw. nachdrucken: Druckerliste holen, Dialog mit Druckerwahl und Wahl bei ungerader Anzahl.
    *  print or reprint a label: fetch printers, dialog with printer choice and odd-count choice. */
   void etikettDialog(String nr, String ungerade, int warteschlange, boolean immer) {
      Api api = e.api();
      hintergrundDialog(api::drucker, liste -> {
         if (liste.isEmpty()) {
            hinweis(T.k("begriffe.etikett"), T.k("app_allgemein.akku_werkzeug_ist_kein"));
            return;
         }
         if (immer && liste.size() == 1) {
            etikettDrucken(nr, Json.str(Json.obj(liste.get(0)), "name"), ungerade);
            return;
         }
         druckDialog(nr, liste, ungerade, warteschlange, immer);
      }, T.k("app_allgemein.etikett_nicht_moeglich"));
   }

   /** Dialog mit Druckerwahl und der Wahl, was bei ungerader Etikettenzahl geschieht.
    *  Dialog with printer choice and the choice of what happens with an odd number of labels. */
   void druckDialog(String nr, List<Object> liste, String ungerade, int warteschlange, boolean immer) {
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, p, p, 0);
      String frage = immer ? T.k("app_allgemein.etikett_akku", "nummer", nr)
            : T.k("app_allgemein.etikett_akku_drucken", "nummer", nr);
      if (warteschlange > 0) frage += " " + T.k("app_allgemein.sammel_warteschlange_liegen_schon", "anzahl", warteschlange);
      l.addView(Ui.text(this, frage));
      l.addView(Ui.klein(this, T.k("app_allgemein.drucker")));
      Spinner dr = druckerWahl(liste);
      l.addView(dr, new LinearLayout.LayoutParams(-1, -2));
      l.addView(Ui.klein(this, T.k("app_allgemein.bei_ungerader_anzahl_zwei")));
      RadioGroup rg = new RadioGroup(this);
      String[] texte = {T.k("app_allgemein.zweites_etikett_derselben_nummer"),
            T.k("app_allgemein.sammeln_bis_seite_voll"),
            T.k("app_allgemein.freie_haelfte_leer_lassen")};
      int vorgabe = java.util.Arrays.asList(UNGERADE).indexOf(ungerade);
      if (vorgabe < 0) vorgabe = 0;
      for (int i = 0; i < UNGERADE.length; i++) {
         RadioButton rb = new RadioButton(this);
         rb.setText(texte[i]);
         rb.setId(View.generateViewId());
         rb.setMinHeight(Ui.dp(this, 44));
         rg.addView(rb);
         if (i == vorgabe) rg.check(rb.getId());
      }
      l.addView(rg);
      ScrollView sv = new ScrollView(this);
      sv.addView(l);
      new AlertDialog.Builder(this).setTitle(immer ? T.k("knopf.etikett_drucken") : T.k("app_allgemein.etikett_drucken"))
            .setView(sv)
            .setPositiveButton(T.k("knopf.etikett_drucken"), (d, w) -> {
               int i = rg.indexOfChild(rg.findViewById(rg.getCheckedRadioButtonId()));
               String u = UNGERADE[i < 0 ? 0 : i];
               etikettDrucken(nr, druckerGewaehlt(dr, liste), u);
            })
            .setNegativeButton(immer ? T.k("knopf.abbrechen") : T.k("app_allgemein.nicht_drucken"), null).show();
   }

   /** Druckauftrag an den Dienst senden; ein zweiter Tipp während des Drucks wird ignoriert.
    *  Send the print job to the service; a second tap while printing is ignored. */
   void etikettDrucken(String nr, String drucker, String ungerade) {
      if (!laufend.add("druck:" + nr)) return;           // Doppeltipp-Schutz / double-tap guard
      Api api = e.api();
      hintergrundDialog(() -> {
         try { return api.etikettDrucken(java.util.Collections.singletonList(nr), drucker, ungerade); }
         finally { ui.post(() -> laufend.remove("druck:" + nr)); }
      }, r -> {
         // 0.9.2: gesammelt (Seite noch nicht voll) → „1 von 2 gesammelt“ mit „Jetzt drucken“ / „Weiter sammeln“
         // 0.9.2: collected (page not yet full) → "1 of 2 collected" with "print now" / "keep collecting"
         if (Json.num(r, "gesammelt", 0) > 0) {
            new AlertDialog.Builder(this).setTitle(T.k("app_allgemein.etikett_gesammelt"))
                  .setMessage(Json.str(r, "meldung"))
                  .setPositiveButton(T.k("w_lotse.jetzt_drucken"), (d, w) -> {
                     if (!laufend.add("warteschlange")) return;
                     hintergrundDialog(() -> {
                        try { return api.warteschlangeDrucken(drucker); }
                        finally { ui.post(() -> laufend.remove("warteschlange")); }
                     }, r2 -> Toast.makeText(this, Json.str(r2, "meldung"), Toast.LENGTH_LONG).show(),
                           T.k("app_allgemein.nicht_gedruckt"));
                  })
                  .setNegativeButton(T.k("app_allgemein.weiter_sammeln"), null).show();
            return;
         }
         Toast.makeText(this, Json.str(r, "meldung").isEmpty() ? T.k("app_allgemein.etikett_gedruckt")
               : Json.str(r, "meldung"), Toast.LENGTH_LONG).show();
      }, T.k("app_allgemein.nicht_gedruckt"));
   }
}
