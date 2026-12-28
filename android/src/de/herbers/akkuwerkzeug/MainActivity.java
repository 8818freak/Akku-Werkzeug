// Mathias Akku-Werkzeug – Android-App (Fahrplan-Stufe 0.85, Nacharbeit 0.86, App 0.88: Akku anlegen,
// App 0.90: gleiche Gliederung wie Desktop und Webseite, gemeinsamer Textkatalog, Akkuliste sortier-/filterbar)
// Hauptfenster mit Reitern in der verbindlichen Reihenfolge Übersicht – Ladelotse – Akkus – Auswertung – Meldungen –
// Einstellungen/Konto (Katalogschlüssel nav.*). Unter „Akkus“: Akku anlegen, Akkutyp suchen, Wo steckt …?, Gastakkus;
// unter „Einstellungen/Konto“: Sprache, Verbindung, Hilfe. Oberfläche im Code aufgebaut (Raw-SDK-Bau ohne
// Gradle/AndroidX/Google). Netz nur zur eingetragenen Adresse und erst, wenn der Benutzer „Verbinden“ drückt.
// main window with tabs in the agreed order overview – charging pilot – batteries – analysis – notifications –
// settings/account (catalogue keys nav.*). Under "batteries": create battery, find battery type, where is …?, guest
// batteries; under "settings/account": language, connection, help. UI built in code (raw SDK build). Network only to
// the configured address and only after the user pressed "Connect".
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.Manifest;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.AutoCompleteTextView;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;
import de.herbers.akkuwerkzeug.kern.Kopplung;
import de.herbers.akkuwerkzeug.kern.Rolle;

public class MainActivity extends Basis {
   static final int SCAN_AKKU = 1, SCAN_LOTSE = 2, SCAN_KOPPLUNG = 3, SCAN_WO = 4, SCAN_EINFACH = 5, RECHT_KAMERA = 10,
         RECHT_MELDUNG = 11;
   /** 0.90: Reiter in der Reihenfolge der gemeinsamen Gliederung (Schlüssel nav.*). / tabs in the shared order. */
   static final String[][] REITER = {
      {"uebersicht", "nav.uebersicht"}, {"lotse", "nav.ladelotse"}, {"akkus", "nav.akkus"},
      {"auswertung", "nav.auswertung"}, {"meldungen", "nav.meldungen"}, {"einstellungen", "nav.einstellungen_konto"}};

   private LinearLayout leiste, inhalt;
   private ScrollView rollen;
   private String reiter = "uebersicht";
   private String unterseite = "";                 // 0.90: Unterseite im Reiter Akkus / sub-page in the batteries tab
   private int scanZiel;
   private boolean sichtbar;

   // Ladelotse-Zustand / charging pilot state
   private String lotseAkku = "", lotseZweck = "voll";
   private Map<String, Object> vorschlag, gewaehlt;

   // Mac-App 0.9.3: Rolle „Einfach“ – eigene Startseite, nur zwei Reiter / role "Simple" – own start page, two tabs
   private EinfachSeite einfachSeite;
   private String einfachAkku = "";

   // ------------------------------------------------------------------ Lebenslauf / lifecycle
   // Aufbau des Hauptfensters: Reiterleiste, Statuszeile und Inhalt; ohne Verbindung startet die App in den
   // Einstellungen, sonst in der Übersicht (oder auf der Seite, die eine Benachrichtigung verlangt).
   // builds the main window: tab bar, status line and content; without a connection the app starts in the
   // settings, otherwise in the overview (or on the page a notification asks for).
   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      Meldungen.kanaeleAnlegen(this);
      LinearLayout wurzel = Ui.spalte(this);
      wurzel.setBackgroundColor(getResources().getColor(
            (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                  == android.content.res.Configuration.UI_MODE_NIGHT_YES ? R.color.hintergrund_dunkel : R.color.hintergrund, null));
      // 0.87: Reiterleiste in zwei Zeilen zu je drei Reitern – alle sechs sind immer sichtbar.
      // 0.87: tab bar in two rows of three – all six are always visible.
      leiste = Ui.spalte(this);
      int lp = Ui.dp(this, 4);
      leiste.setPadding(lp, lp, lp, 0);
      wurzel.addView(leiste);
      statuszeile = Ui.klein(this, "");
      int p = Ui.dp(this, 12);
      statuszeile.setPadding(p, Ui.dp(this, 4), p, 0);
      wurzel.addView(statuszeile);
      rollen = new ScrollView(this);
      inhalt = Ui.spalte(this);
      inhalt.setPadding(p, 0, p, Ui.dp(this, 24));
      rollen.addView(inhalt);
      wurzel.addView(rollen, new LinearLayout.LayoutParams(-1, 0, 1));
      setContentView(wurzel);
      setTitle(T.NAME);
      if (e.verbunden()) texteNachladen();
      if (!absichtAuswerten(getIntent())) reiterZeigen(!e.verbunden() ? "einstellungen" : "uebersicht");
      if (e.verbunden()) rolleAbgleichen();
   }

   /** Mac-App 0.9.3: Rolle beim Start vom Dienst holen (ich); hat sie sich geändert, Oberfläche umstellen.
    *  0.9.3: fetch the role from the service at start; if it changed, switch the interface. */
   void rolleAbgleichen() {
      if (!"benutzer".equals(e.modus())) { e.einfach(false); return; }
      Api api = e.api();
      netz.execute(() -> {
         try {
            boolean ein = Rolle.einfach(api.ich());
            if (ein != e.einfach()) {
               e.einfach(ein);
               ui.post(() -> reiterZeigen(ein ? "einfach" : "uebersicht"));
            }
         } catch (Exception x) {
            // keine Verbindung: gemerkte Rolle gilt weiter / no connection: the remembered role stays
         }
      });
   }

   /** Mac-App 0.9.3: Ablehnung „in der einfachen Oberfläche nicht möglich“ → Rolle wurde umgestellt, einfache
    *  Oberfläche zeigen; der Text des Dienstes erscheint wie jeder Fehler.
    *  0.9.3: refusal "not possible in the simple interface" → role changed, show the simple interface. */
   @Override
   void fehler(Exception x) {
      if (Rolle.einfachFehler(x) && !e.einfach()) {
         e.einfach(true);
         reiterZeigen("einfach");
      }
      super.fehler(x);
   }

   // App lief schon: neue Absicht (z. B. Tipp auf eine Benachrichtigung) auswerten.
   // app was already running: evaluate the new intent (e.g. a tap on a notification).
   @Override
   protected void onNewIntent(Intent i) {
      super.onNewIntent(i);
      absichtAuswerten(i);
   }

   /** Reiter/Ladelotse aus einer Absicht (Benachrichtigung, Akku-Detail). true = Seite gezeigt.
    *  tab/pilot from an intent (notification, battery detail). true = page shown. */
   boolean absichtAuswerten(Intent i) {
      String r = i.getStringExtra("reiter");
      String akku = i.getStringExtra("akku");
      if (akku != null && e.verbunden() && e.einfach()) {         // Mac-App 0.9.3: einfache Startseite / simple page
         einfachAkku = akku;
         reiterZeigen("einfach");
         return true;
      }
      if (akku != null && e.verbunden()) {
         String zweck = i.getStringExtra("zweck");
         if (zweck != null) lotseMit(akku, zweck);
         else { lotseAkku = akku; vorschlag = null; reiterZeigen("lotse"); }
         return true;
      }
      if (r == null) return false;
      reiterZeigen(r);
      return true;
   }

   // Sichtbar: Abfragetakt wieder anwerfen (im Hintergrund fragt die App den Mac nicht ab).
   // visible: restart the polling timer (in the background the app does not poll the Mac).
   @Override
   protected void onResume() {
      super.onResume();
      sichtbar = true;
      ui.removeCallbacks(takt);
      // 0.86: beim Zurückkehren in die App sofort auffrischen / refresh at once when returning to the app
      ui.post(takt);
   }

   @Override
   protected void onPause() {
      super.onPause();
      sichtbar = false;
      ui.removeCallbacks(takt);
   }

   /** „Zurück“ auf einer Unterseite der Akkus führt zur Akkuliste. / back on a batteries sub-page → list. */
   @Override
   public void onBackPressed() {
      if (anlegenOffen || !unterseite.isEmpty()) reiterZeigen("akkus");
      else super.onBackPressed();
   }

   private int taktZaehler;
   /** Live-Auffrischung nur bei sichtbarem Fenster: Übersicht alle 3 s, Ladelotse (Vorschlag und Pläne) alle 3 s,
    *  Akkuliste alle 30 s, Meldungen alle 15 s.
    *  live refresh only while visible: overview and pilot every 3 s, battery list every 30 s, notifications 15 s. */
   private final Runnable takt = new Runnable() {
      @Override
      public void run() {
         if (!sichtbar) return;
         ui.removeCallbacks(this);
         taktZaehler++;
         if (e.verbunden()) {
            if ("einfach".equals(reiter) && einfachSeite != null) einfachSeite.laden();     // Mac-App 0.9.3
            if ("uebersicht".equals(reiter)) uebersichtLaden(false);
            if ("lotse".equals(reiter)) lotseAuffrischen();
            if ("akkus".equals(reiter) && unterseite.isEmpty() && taktZaehler % 10 == 0) akkusLaden(false);
            if (taktZaehler % 5 == 0) {
               netz.execute(() -> {
                  int n = Meldungen.abholen(getApplicationContext());
                  if (n > 0) ui.post(() -> { if ("meldungen".equals(reiter)) reiterZeigen("meldungen"); });
               });
            }
         }
         ui.postDelayed(this, 3000);
      }
   };

   /** 0.90: neuere Katalogfassung vom Mac holen (nur eingetragene Adresse; übernommen nur bei anderer Version).
    *  0.90: fetch a newer catalogue from the Mac (configured address only; taken over only if the version differs). */
   void texteNachladen() {
      Api api = e.api();
      netz.execute(() -> {
         try {
            if (T.macFassung(getApplicationContext(), api.texteJson())) ui.post(() -> reiterZeigen(reiter));
         } catch (Exception x) {
            // älterer Dienst ohne /texte.json: eingebaute Texte genügen / older service: built-in texts suffice
         }
      });
   }

   void reiterZeigen(String r) {
      if ("verbindung".equals(r)) r = "einstellungen";       // alte Namen / old names
      // Mac-App 0.9.3: Rolle „Einfach“ – nur Startseite und Einstellungen/Konto / role "Simple": start page + settings
      boolean einfach = e.einfach() && e.verbunden();
      r = Rolle.reiter(einfach, r);
      if ("gaeste".equals(r)) { reiterZeigen("akkus"); gaesteZeigen(); return; }
      reiter = r;
      einfachSeite = null;
      unterseite = "";
      generation++;
      anlegenOffen = false;                        // App 0.88: Seite „Akku anlegen“ verlassen / leave create page
      leiste.removeAllViews();
      LinearLayout reihe = null;
      final String[][] liste = einfach ? Rolle.REITER_EINFACH : REITER;
      for (int i = 0; i < liste.length; i++) {
         final String[] x = liste[i];
         if (i % 3 == 0) {
            reihe = new LinearLayout(this);
            reihe.setOrientation(LinearLayout.HORIZONTAL);
            leiste.addView(reihe, new LinearLayout.LayoutParams(-1, -2));
         }
         Button k = Ui.reiterKnopf(this, T.k(x[1]), x[0].equals(r), v -> reiterZeigen(x[0]));
         reihe.addView(k, new LinearLayout.LayoutParams(0, -2, 1));
      }
      inhalt.removeAllViews();
      rollen.scrollTo(0, 0);
      status("", false);
      if (!e.verbunden() && !r.equals("einstellungen")) {
         inhalt.addView(Ui.titel(this, T.k("app_allgemein.noch_nicht_verbunden")));
         inhalt.addView(Ui.text(this, T.k("app_allgemein.zuerst_unter_einstellungen_konto")));
         inhalt.addView(Ui.knopf(this, T.k("nav.einstellungen_konto"), v -> reiterZeigen("einstellungen")));
         return;
      }
      switch (r) {
         case "einfach":                                       // Mac-App 0.9.3
            einfachSeite = new EinfachSeite(this);
            einfachSeite.aufbauen(inhalt, einfachAkku);
            einfachAkku = "";
            break;
         case "uebersicht": uebersicht(); break;
         case "lotse": lotse(); break;
         case "akkus": akkus(); break;
         case "auswertung": auswertung(); break;
         case "meldungen": meldungen(); break;
         default: einstellungen();
      }
   }

   /** 0.90: Unterseite im Reiter Akkus beginnen (Zurück-Knopf oben). / start a sub-page in the batteries tab. */
   void unterseiteBeginnen(String name, String titel) {
      generation++;
      unterseite = name;
      anlegenOffen = false;
      akkuListe = null;
      akkuErin = null;
      inhalt.removeAllViews();
      rollen.scrollTo(0, 0);
      status("", false);
      inhalt.addView(Ui.knopf(this, "‹ " + T.k("knopf.zurueck") + " · " + T.k("nav.akkus"), v -> reiterZeigen("akkus")),
            new LinearLayout.LayoutParams(-1, -2));
      inhalt.addView(Ui.titel(this, titel));
   }

   // ------------------------------------------------------------------ Übersicht / overview
   private LinearLayout uebersichtBereich;

   void uebersicht() {
      inhalt.addView(Ui.titel(this, T.k("app_uebersicht.geraete_kanaele")));
      uebersichtBereich = Ui.spalte(this);
      inhalt.addView(uebersichtBereich);
      uebersichtBereich.addView(Ui.klein(this, T.k("allgemein.laden")));
      uebersichtLaden(true);
      // 0.86: Ladegeräte mit Merk-Status (nur ansehen; ändern im Programm am Mac)
      // 0.86: chargers with remembered status (view only; change in the program on the Mac)
      inhalt.addView(Ui.titel(this, T.k("app_uebersicht.ladegeraete_gemerkt")));
      LinearLayout gl = Ui.spalte(this);
      inhalt.addView(gl);
      Api api = e.api();
      hintergrund(api::geraete, r -> geraeteListe(gl, r));
   }

   void geraeteListe(LinearLayout gl, Map<String, Object> r) {
      gl.removeAllViews();
      if (r == null) {
         gl.addView(Ui.klein(this, T.k("app_uebersicht.dieser_dienst_kennt_noch")));
         return;
      }
      for (Object o : Json.arr(r.get("geraete"))) {
         Map<String, Object> g = Json.obj(o);
         String m = Json.str(g, "merken");
         int farbe = "eigen".equals(m) ? Ui.GRUEN : "leih".equals(m) ? Ui.GELB : Ui.GRAU;
         LinearLayout k = Ui.karte(this, farbe);
         // Mac-App 0.9.2: Zeile 1 eigener Name · Aufstellort, Zeile 2 Hersteller · Typ · Firmware (älterer Dienst:
         // wie bisher) / line 1 own name · location, line 2 manufacturer · type · firmware (older service: as before)
         String z1 = Json.str(g, "anzeige_zeile1"), z2 = Json.str(g, "anzeige_zeile2");
         TextView kopf = Ui.text(this, !z1.isEmpty() ? z1
               : (Json.str(g, "name").isEmpty() ? Json.str(g, "modell") : Json.str(g, "name"))
               + "  (" + Json.str(g, "modell") + ")");
         kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
         k.addView(kopf);
         if (!z2.isEmpty()) k.addView(Ui.klein(this, z2));
         Map<String, Object> kn = Json.obj(g.get("kanalnamen"));
         if (!kn.isEmpty()) {
            StringBuilder sb = new StringBuilder();
            for (Map.Entry<String, Object> en : kn.entrySet())
               sb.append(sb.length() > 0 ? " · " : "").append(T.k("geraetename.kanal_mit_name", "nr", en.getKey(),
                     "name", String.valueOf(en.getValue())));
            k.addView(Ui.klein(this, sb.toString()));
         }
         if (Json.bool(r, "umbenennen")) {
            List<String> orte = new ArrayList<>();
            for (Object oo : Json.arr(r.get("orte"))) orte.add(String.valueOf(oo));
            k.addView(Ui.knopf(this, T.k("geraetename.umbenennen"), v -> geraetUmbenennen(gl, g, orte,
                  (int) Json.num(r, "max_laenge", 40))));
         }
         String st = "eigen".equals(m) ? T.k("app_uebersicht.eigenes_geraet")
               : "leih".equals(m) ? T.k("app_uebersicht.leih_testgeraet")
               : Json.bool(g, "frage_offen") ? T.k("app_uebersicht.neu_mac_entscheiden_eigenes")
               : T.k("app_uebersicht.noch_nicht_gemerkt");
         st += " · " + (Json.bool(g, "verbunden") ? T.k("app_uebersicht.verbunden")
               : Json.bool(g, "eingerichtet") ? T.k("app_uebersicht.nicht_verbunden")
               : T.k("app_uebersicht.nicht_eingerichtet"));
         k.addView(Ui.text(this, st));
         TextView fwh = firmwareHinweis(g);          // Mac-App 0.9.2: Firmware-Hinweis / firmware notice
         if (fwh != null) k.addView(fwh);
         // Mac-App 0.9.2: Unterlagen und Artikel je Gerät / documents and articles per device
         if (!Json.str(g, "treiber").isEmpty())
            k.addView(Ui.knopf(this, T.k("unterlagen.knopf"), v -> unterlagenZeigen(Json.str(g, "treiber"))));
         String z = Json.str(g, "zuletzt_verbunden").replace('T', ' ');
         if (!z.isEmpty()) k.addView(Ui.klein(this, T.k("app_uebersicht.zuletzt_verbunden", "zeit", z)));
         gl.addView(k);
      }
      gl.addView(Ui.klein(this, Json.bool(r, "ausgeschaltete_anbieten")
            ? T.k("app_uebersicht.ladelotse_bietet_auch_ausgeschaltete")
            : T.k("app_uebersicht.ladelotse_bietet_nur_verbundene")));
   }

   /** Mac-App 0.9.2: Ladegerät umbenennen – eigener Name, Aufstellort (Vorschläge wie beim Einsatzort), Namen je
    *  Kanal; speichert über POST geraete/&lt;g&gt;/name (Recht „steuern“, Fehler kommen als Dialog).
    *  Mac app 0.9.2: rename a charger – own name, location (suggestions like the place of use), names per channel. */
   void geraetUmbenennen(LinearLayout gl, Map<String, Object> g, List<String> orte, int maxL) {
      LinearLayout l = Ui.spalte(this);
      String z2 = Json.str(g, "anzeige_zeile2");
      l.addView(Ui.klein(this, Json.str(g, "anzeige_zeile1") + (z2.isEmpty() ? "" : "\n" + z2)));
      android.text.InputFilter[] laenge = {new android.text.InputFilter.LengthFilter(maxL)};
      l.addView(Ui.klein(this, T.k("geraetename.eigener_name")));
      EditText name = new EditText(this);
      name.setSingleLine(true);
      name.setText(Json.str(g, "anzeigename"));
      name.setHint(T.k("geraetename.eigener_name_bsp"));
      name.setFilters(laenge);
      l.addView(name);
      l.addView(Ui.klein(this, T.k("geraetename.aufstellort")));
      AutoCompleteTextView ort = vorschlagFeld(orte, Json.str(g, "ort"), T.k("geraetename.aufstellort_bsp"));
      ort.setFilters(laenge);
      l.addView(ort);
      Map<String, Object> kn = Json.obj(g.get("kanalnamen"));
      int n = (int) Json.num(g, "kanaele", 0);
      for (String s : kn.keySet()) {
         try { n = Math.max(n, Integer.parseInt(s)); } catch (NumberFormatException x) { /* übergehen / skip */ }
      }
      Map<String, EditText> felder = new LinkedHashMap<>();
      if (n > 0) l.addView(Ui.klein(this, T.k("geraetename.kanalnamen")));
      for (int k = 1; k <= n; k++) {
         EditText f = new EditText(this);
         f.setSingleLine(true);
         f.setHint(T.k("geraetename.kanal", "nr", k) + " – " + T.k("geraetename.kanal_bsp"));
         Object alt = kn.get(String.valueOf(k));
         f.setText(alt == null ? "" : String.valueOf(alt));
         f.setFilters(laenge);
         l.addView(f);
         felder.put(String.valueOf(k), f);
      }
      l.addView(Ui.klein(this, T.k("geraetename.hinweis", "max", maxL)));
      ScrollView sv = new ScrollView(this);
      sv.addView(l);
      String id = Json.str(g, "merk_id").isEmpty() ? Json.str(g, "id") : Json.str(g, "merk_id");
      new AlertDialog.Builder(this).setTitle(T.k("geraetename.titel")).setView(sv)
            .setPositiveButton(T.k("knopf.speichern"), (d, w) -> {
               Map<String, Object> neu = Json.map();
               for (Map.Entry<String, EditText> en : felder.entrySet())
                  neu.put(en.getKey(), en.getValue().getText().toString());
               String nn = name.getText().toString(), oo = ort.getText().toString();
               Api api = e.api();
               hintergrundDialog(() -> api.geraetBenennen(id, nn, oo, neu), r -> {
                  Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_SHORT).show();
                  hintergrund(api::geraete, r2 -> geraeteListe(gl, r2));
               }, T.k("geraetename.titel"));
            })
            .setNegativeButton(T.k("knopf.abbrechen"), null).show();
   }

   /** Mac-App 0.9.2: „Unterlagen und Artikel“ eines Treibers als Dialog. Die Liste kommt vom Rechner; die Links
    *  öffnen sich erst beim Antippen im Browser. / "documents and articles" of a driver as a dialog; the list comes
    *  from the computer, links open only when tapped. */
   void unterlagenZeigen(String treiber) {
      Api api = e.api();
      hintergrund(() -> api.unterlagen(treiber), d -> {
         StringBuilder s = new StringBuilder(Json.str(d, "erklaerung"));
         if (Json.arr(d.get("dokumente")).isEmpty() && Json.arr(d.get("artikel")).isEmpty())
            s.append("\n\n").append(Json.str(d, "keine"));
         for (String teil : new String[]{"dokumente", "artikel"}) {
            List<Object> l = Json.arr(d.get(teil));
            if (l.isEmpty()) continue;
            s.append("\n\n").append(Json.str(d, teil + "_titel")).append(":");
            for (Object o : l) {
               Map<String, Object> x = Json.obj(o);
               s.append("\n\n• ").append(Json.str(x, "titel"));
               if (!Json.str(x, "zusatz").isEmpty()) s.append(" (").append(Json.str(x, "zusatz")).append(")");
               for (Object lo : Json.arr(x.get("links"))) {
                  Map<String, Object> ln = Json.obj(lo);
                  s.append("\n   ").append(Json.str(ln, "text")).append(": ").append(Json.str(ln, "url"));
               }
               if (!Json.str(x, "hinweis").isEmpty()) s.append("\n   ").append(Json.str(x, "hinweis"));
            }
         }
         TextView tv = Ui.klein(this, s.toString());
         tv.setTextIsSelectable(true);
         android.text.util.Linkify.addLinks(tv, android.text.util.Linkify.WEB_URLS);
         int p = (int) (12 * getResources().getDisplayMetrics().density);
         tv.setPadding(p, p, p, p);
         android.widget.ScrollView sv = new android.widget.ScrollView(this);
         sv.addView(tv);
         new AlertDialog.Builder(this).setTitle(Json.str(d, "titel")).setView(sv)
               .setPositiveButton(T.k("knopf.schliessen"), null).show();
      });
   }

   /** Mac-App 0.9.2: Firmware-Hinweis eines Geräts als kleiner Text mit Herstellerlinks (null = keiner). Die App
    *  spielt nie eine Firmware ein. / firmware notice of a device as small text with manufacturer links (null = none);
    *  the app never flashes firmware. */
   TextView firmwareHinweis(Map<String, Object> g) {
      Object o = g.get("firmware_hinweis");
      if (!(o instanceof Map)) return null;
      Map<String, Object> h = Json.obj(o);
      if (Json.str(h, "text").isEmpty()) return null;
      StringBuilder s = new StringBuilder(T.k("firmware_hinweis.titel")).append(": ").append(Json.str(h, "text"));
      if (!"neuer".equals(Json.str(h, "art"))) {
         for (String k : new String[]{"aenderungen", "empfehlung", "treiber_text"})
            if (!Json.str(h, k).isEmpty()) s.append("\n").append(Json.str(h, k));
      }
      if (!Json.str(h, "update_text").isEmpty()) s.append("\n").append(Json.str(h, "update_text"));
      for (String k : new String[]{"bezug", "werkzeug", "anleitung"}) {
         Object eo = h.get(k);
         if (!(eo instanceof Map)) continue;
         Map<String, Object> e = Json.obj(eo);
         s.append("\n").append(T.k("firmware_hinweis." + k)).append(": ").append(Json.str(e, "name"));
         if (!Json.str(e, "link").isEmpty()) s.append(" – ").append(Json.str(e, "link"));
         if (!Json.str(e, "hinweis").isEmpty()) s.append(" – ").append(Json.str(e, "hinweis"));
      }
      for (Object w : Json.arr(h.get("warnungen"))) s.append("\n• ").append(String.valueOf(w));
      if (!Json.str(h, "rat").isEmpty()) s.append("\n").append(Json.str(h, "rat"));
      TextView t = Ui.klein(this, s.toString());
      t.setTextColor(0xFF3366CC);
      android.text.util.Linkify.addLinks(t, android.text.util.Linkify.WEB_URLS);
      return t;
   }

   void uebersichtLaden(boolean erst) {
      Api api = e.api();
      hintergrund(api::status, st -> {
         if (uebersichtBereich == null || !"uebersicht".equals(reiter)) return;
         uebersichtBereich.removeAllViews();
         boolean steuern = Json.bool(st, "steuern");
         List<Object> geraete = Json.arr(st.get("geraete"));
         if (geraete.isEmpty()) uebersichtBereich.addView(Ui.text(this, T.k("app_uebersicht.keine_geraete_eingerichtet")));
         for (Object go : geraete) {
            Map<String, Object> g = Json.obj(go);
            boolean verb = Json.bool(g, "verbunden");
            // 0.87: Modell nur in Klammern, wenn es vom Namen abweicht („ALC 7000 Expert (ALC 7000 Expert)“)
            // 0.87: model in brackets only if it differs from the name
            String gn = Json.str(g, "name"), gm = Json.str(g, "modell");
            // Mac-App 0.9.2: eigener Name · Aufstellort oben, Gerätedaten darunter (älterer Dienst: wie bisher)
            // Mac app 0.9.2: own name · location on top, device data below (older service: as before)
            String gz1 = Json.str(g, "anzeige_zeile1"), gz2 = Json.str(g, "anzeige_zeile2");
            uebersichtBereich.addView(Ui.titel(this, (!gz1.isEmpty() ? gz1 : (gn.isEmpty() ? gm : gn)
                  + (gm.isEmpty() || gm.equals(gn) || gn.isEmpty() ? "" : "  (" + gm + ")"))
                  + (verb ? "" : T.k("app_uebersicht.nicht_verbunden_2"))));
            if (!gz1.isEmpty() && !gz2.isEmpty()) uebersichtBereich.addView(Ui.klein(this, gz2));
            // 0.9.1: Schreibsperre ungeprüfter Treiber klar zeigen (Text kommt übersetzt vom Dienst)
            // 0.9.1: show the write lock of unverified drivers clearly (text comes translated from the service)
            String sperre = Json.str(g, "schreibsperre");
            if (!sperre.isEmpty()) {
               TextView sp = Ui.klein(this, "\u26a0 " + sperre);
               sp.setTextColor(0xFFC06000);                // orange wie im Desktop-Kopf / orange as in the desktop header
               uebersichtBereich.addView(sp);
            }
            // Mac-App 0.9.2: Firmware-Hinweis (Text kommt übersetzt vom Dienst; nie ein Update aus der App)
            // 0.9.2: firmware notice (text comes translated from the service; never an update from the app)
            TextView fw = firmwareHinweis(g);
            if (fw != null) uebersichtBereich.addView(fw);
            for (Object ko : Json.arr(g.get("kanaele"))) {
               Map<String, Object> k = Json.obj(ko);
               String ga = Json.str(g, "anzeige");          // Mac-App 0.9.2: kurzer eigener Name / short own name
               uebersichtBereich.addView(kanalKarte(Json.str(g, "id"), ga.isEmpty() ? Json.str(g, "name") : ga, k,
                     steuern && verb));
            }
         }
         uebersichtBereich.addView(Ui.klein(this, T.k("allgemein.stand", "zeit", Json.str(st, "zeit").replace('T', ' '))
               + " · " + T.k("app_uebersicht.abgefragt_frischt_alle_3", "zeit", uhrzeit())));
         status("", false);
      });
   }

   /** Kanalkarte: Farbe und Symbol nach Statuscode 0–6 wie Desktop-Kachel und Webseite (gestaltung.toml).
    *  channel card: colour and symbol by status code 0–6 like the desktop tile and the web page. */
   View kanalKarte(String gid, String gname, Map<String, Object> k, boolean steuern) {
      boolean laeuft = Json.bool(k, "laeuft");
      int code = (int) Json.num(k, "statuscode", Json.bool(k, "fehler") ? 6 : laeuft ? 2 : Json.bool(k, "fertig") ? 5 : 1);
      int farbe = Ui.zustandFarbe(this, code);
      LinearLayout c = Ui.karte(this, farbe);
      LinearLayout kz = new LinearLayout(this);
      kz.setGravity(android.view.Gravity.CENTER_VERTICAL);
      // Mac-App 0.9.2: eigener Kanalname angehängt („… Kanal 1 – Hochstrom“) / own channel name appended
      String kname = Json.str(k, "kanalname");
      TextView kopf = Ui.text(this, T.k("meldungstext.kanal_titel", "geraet", gname, "kanal", Json.str(k, "nr"))
            + (kname.isEmpty() ? "" : " – " + kname));
      kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      kz.addView(kopf, new LinearLayout.LayoutParams(0, -2, 1));
      String st = Json.str(k, "status");
      if (st.isEmpty()) st = T.k("zustand.s" + code);
      kz.addView(Ui.marke(this, Ui.zustandSymbol(code) + " " + st, farbe));
      c.addView(kz);
      c.addView(Ui.text(this, Json.str(k, "programm") + " · " + Json.str(k, "akkutyp") + " · "
            + T.zellen(Json.str(k, "zellen")) + " · "
            + T.zahl(Json.num(k, "kapazitaet_nenn_ah", 0), 2) + " Ah"));
      String werte = T.zahl(Json.num(k, "spannung_v", 0), 3) + " V · " + T.zahl(Json.num(k, "strom_a", 0), 3) + " A · "
            + T.zahl(Json.num(k, "kapazitaet_mah", 0), 0) + " mAh";
      if (Json.num(k, "dauer_s", 0) > 0) werte += " · " + T.dauer(Json.num(k, "dauer_s", 0));
      if (k.get("restzeit_s") != null) werte += " · " + T.k("app_uebersicht.rest", "dauer", T.dauer(Json.num(k, "restzeit_s", 0)));
      if (k.get("temperatur_c") != null) werte += " · " + T.zahl(Json.num(k, "temperatur_c", 0), 1) + " °C";
      c.addView(Ui.text(this, werte));
      // Mac-App 0.9.3: Kontakt-Hinweis bei Flachkopf-Akkus und „kein Akku“ (Feld nur dann vorhanden)
      // 0.9.3: contact hint for flat-top batteries and "no battery" (field present only then)
      if (!Json.str(k, "flachkopf_hinweis").isEmpty()) {
         TextView fh = Ui.klein(this, T.k("flachkopf.hinweis"));
         fh.setTextColor(Ui.ROT);
         c.addView(fh);
      }
      String akku = Json.str(k, "akku");
      if (!akku.isEmpty()) {
         TextView at = Ui.klein(this, T.k("detail.titel", "nummer", akku) + " ›");
         at.setTextColor(Ui.BLAU);
         at.setOnClickListener(v -> akkuOeffnen(akku));
         at.setMinHeight(Ui.dp(this, 36));
         at.setGravity(android.view.Gravity.CENTER_VERTICAL);
         c.addView(at);
      }
      int nr = (int) Json.num(k, "nr", 1);
      c.setOnClickListener(v -> kanalAktion(gid, gname, nr, laeuft, steuern));
      return c;
   }

   void kanalAktion(String gid, String gname, int nr, boolean laeuft, boolean steuern) {
      if (!steuern) {
         Toast.makeText(this, T.k("app_uebersicht.steuern_ueber_schnittstelle_ist"), Toast.LENGTH_LONG).show();
         return;
      }
      String titel = T.k("meldungstext.kanal_titel", "geraet", gname, "kanal", nr);   // 0.87: statt „K1“ / instead of "K1"
      if (laeuft) {
         new AlertDialog.Builder(this).setTitle(titel)
               .setMessage(T.k("app_uebersicht.diesen_kanal_wirklich_stoppen"))
               .setPositiveButton(T.k("knopf.stopp"), (d, w) -> kanalBefehl(gid, nr, "stopp", null))
               .setNegativeButton(T.k("knopf.abbrechen"), null).show();
      } else {
         Spinner an = meldungAnWahl();
         LinearLayout l = Ui.spalte(this);
         int p = Ui.dp(this, 16);
         l.setPadding(p, p, p, 0);
         l.addView(Ui.text(this, T.k("app_uebersicht.startet_kanal_einstellung_geraet")));
         l.addView(Ui.klein(this, T.k("app_uebersicht.meldung")));
         l.addView(an);
         new AlertDialog.Builder(this).setTitle(titel).setView(l)
               .setPositiveButton(T.k("knopf.start"), (d, w) ->
                     kanalBefehl(gid, nr, "start", Json.map("meldung_an", MELDUNG_AN[an.getSelectedItemPosition()])))
               .setNegativeButton(T.k("knopf.abbrechen"), null).show();
      }
   }

   void kanalBefehl(String gid, int nr, String aktion, Map<String, Object> d) {
      Api api = e.api();
      hintergrund(() -> api.kanal(gid, nr, aktion, d), r -> {
         Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_LONG).show();
         uebersichtLaden(false);
      });
   }

   static final String[] MELDUNG_AN = {"profil", "handys", "telefon", "niemand"};

   Spinner meldungAnWahl() {
      Spinner s = new Spinner(this);
      s.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, new String[]{
            T.k("app_uebersicht.wie_meinem_profil"), T.k("app_uebersicht.meine_handys"),
            T.k("app_uebersicht.mein_systemtelefon"), T.k("app_uebersicht.niemand")}));
      return s;
   }

   // ------------------------------------------------------------------ Akkus / batteries
   /** 0.90: Sortierschlüssel der Akkuliste (gleich wie Desktop/Webseite, gerechnet im Mac-Dienst) mit Katalogtext.
    *  0.90: sort keys of the battery list (same as desktop/web, computed in the Mac service) with catalogue text. */
   static final String[] SORT = {"nummer", "name", "akkutyp", "chemie", "kapazitaet", "zustand", "ri", "zyklen", "alter",
         "letzter", "faellig", "einsatzort"};
   /** Filter mit festen Werten: Schlüssel → {Wert, Katalogschlüssel} (erster Eintrag = alle). / fixed-value filters. */
   static final String[][] F_ZUSTAND = {{"", "liste.alle"}, {"g0", "gesundheit.g0"}, {"g1", "gesundheit.g1"},
         {"g2", "gesundheit.g2"}, {"g3", "gesundheit.g3"}, {"keine", "gesundheit.keine_daten"}};
   static final String[][] F_FAELLIG = {{"", "liste.alle"}, {"ja", "liste.f_faellig_ja"}, {"ueberfaellig", "liste.f_ueberfaellig"},
         {"bald", "liste.f_bald"}};
   static final String[][] F_IM_GERAET = {{"", "liste.alle"}, {"ja", "liste.f_im_geraet"}, {"ladegeraet", "liste.f_im_ladegeraet"},
         {"einsatz", "liste.f_im_einsatz"}, {"frei", "liste.f_frei"}};
   static final String[][] F_HERKUNFT = {{"eigen", "liste.f_eigen"}, {"gast", "liste.f_gast"}, {"alle", "liste.f_eigen_und_gast"}};

   private LinearLayout akkuListe, akkuErin, akkuFilterBereich;
   private TextView akkuAnzahl;
   private String listeSort = "nummer", listeRichtung = "auf";
   private final Map<String, String> listeFilter = new LinkedHashMap<>();
   private int listeGrenze = 100;
   private boolean filterOffen;
   private Map<String, Object> listeAuswahl;          // auswahl aus der letzten Antwort / choices from the last answer

   void akkus() {
      // Suche per Nummer oder Scan → Akku-Detail / search by number or scan → battery detail
      EditText nr = Ui.feld(this, T.k("app_akkus.akkunummer_12_a0123"), "", false);
      nr.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
      nr.setOnEditorActionListener((v, a, ev) -> { akkuSuchen(nr.getText().toString().trim()); return true; });
      inhalt.addView(nr);
      inhalt.addView(Ui.zeile(this,
            Ui.knopf(this, T.k("knopf.suchen"), v -> akkuSuchen(nr.getText().toString().trim())),
            Ui.knopf(this, T.k("knopf.scannen"), v -> scannen(SCAN_AKKU))));
      String zuletzt = e.zuletztGescannt();
      if (!zuletzt.isEmpty()) {
         LinearLayout z = new LinearLayout(this);
         z.addView(Ui.klein(this, T.k("app_akkus.zuletzt")));
         for (String x : zuletzt.split(",")) z.addView(Ui.knopf(this, x, v -> akkuOeffnen(x)));
         HorizontalScrollView h = new HorizontalScrollView(this);
         h.addView(z);
         inhalt.addView(h);
      }
      // Unterpunkte: anlegen, Typsuche, wo steckt, Gastakkus / sub-items
      LinearLayout anlegenPlatz = Ui.spalte(this);
      inhalt.addView(anlegenPlatz);
      inhalt.addView(Ui.zeile(this,
            Ui.knopf(this, T.k("nav.typsuche") + " …", v -> startActivity(new Intent(this, TypsucheActivity.class))),
            Ui.knopf(this, T.k("app_akkus.wo_steckt"), v -> woZeigen(""))));
      inhalt.addView(Ui.knopf(this, T.k("app_akkus.gastakkus"), v -> gaesteZeigen()),
            new LinearLayout.LayoutParams(-1, -2));
      Api iapi = e.api();
      hintergrund(iapi::info, i -> {
         // App 0.88: „Akku anlegen …“ nur, wenn der Dienst es kann (info.akku_anlegen ab Mac-App 0.8.8)
         // 0.88: "Create battery …" only if the service supports it (info.akku_anlegen from Mac app 0.8.8)
         if (!Json.bool(i, "akku_anlegen") || !"akkus".equals(reiter)) return;
         anlegenPlatz.addView(Ui.grosserKnopf(this, T.k("nav.akku_anlegen") + " …", Ui.BLAU,
               v -> akkuAnlegenZeigen(null)), new LinearLayout.LayoutParams(-1, -2));
      });
      // Liste mit Sortierung und Filter / list with sorting and filters
      inhalt.addView(Ui.titel(this, T.k("liste.titel")));
      akkuFilterBereich = Ui.spalte(this);
      inhalt.addView(akkuFilterBereich);
      akkuAnzahl = Ui.klein(this, "");
      inhalt.addView(akkuAnzahl);
      akkuListe = Ui.spalte(this);
      inhalt.addView(akkuListe);
      akkuListe.addView(Ui.klein(this, T.k("allgemein.laden")));
      inhalt.addView(Ui.titel(this, T.k("app_akkus.faellige_erinnerungen")));
      akkuErin = Ui.spalte(this);
      inhalt.addView(akkuErin);
      listeGrenze = 100;
      akkusLaden(true);
   }

   /** Parameter der Liste aus Sortierung und Filtern. / list parameters from sorting and filters. */
   String listeParameter() {
      Map<String, String> p = new LinkedHashMap<>();
      p.put("sort", listeSort);
      p.put("richtung", listeRichtung);
      p.putAll(listeFilter);
      p.put("grenze", String.valueOf(listeGrenze));
      return Api.parameter(p);
   }

   /** Akkuliste (neu) laden. ansicht = gemerkte Ansicht des Benutzers holen (beim Öffnen).
    *  (re)load the list. ansicht = fetch the user's remembered view (on opening). */
   void akkusLaden(boolean ansicht) {
      akkusLaden(ansicht, false);
   }

   void akkusLaden(boolean ansicht, boolean merken) {
      if (akkuListe == null || !"akkus".equals(reiter) || !unterseite.isEmpty()) return;
      final LinearLayout liste = akkuListe, erin = akkuErin;
      Api api = e.api();
      String param = ansicht ? "grenze=" + listeGrenze : listeParameter();
      hintergrund(() -> api.akkuListe(param, ansicht, merken), r -> {
         if (liste != akkuListe) return;
         if (ansicht) ansichtUebernehmen(r);
         listeAuswahl = Json.obj(r.get("auswahl"));
         if (ansicht || akkuFilterBereich.getChildCount() == 0) filterAufbauen();
         listeZeigen(liste, r);
      });
      hintergrund(api::erinnerungen, r -> {
         if (erin != akkuErin) return;
         erin.removeAllViews();
         List<Object> l = Json.arr(r.get("eintraege"));
         if (l.isEmpty()) erin.addView(Ui.klein(this, T.k("detail.keine_erinnerungen")));
         for (Object o : l) {
            Map<String, Object> x = Json.obj(o);
            LinearLayout k = Ui.karte(this, Ui.faelligFarbe(this, Json.str(x, "zustand")));
            k.addView(Ui.text(this, Json.str(x, "art_name") + ": " + Json.str(x, "nummer") + " " + Json.str(x, "bezeichnung")));
            k.addView(Ui.klein(this, Json.str(x, "text") + " – " + Json.str(x, "grund")));
            String n = Json.str(x, "nummer");
            k.setOnClickListener(v -> akkuOeffnen(n));
            erin.addView(k);
         }
      });
   }

   /** Sortierung/Filter aus der Antwort übernehmen (gemerkte Ansicht). / take sorting/filters from the answer. */
   void ansichtUebernehmen(Map<String, Object> r) {
      if (!Json.str(r, "sort").isEmpty()) listeSort = Json.str(r, "sort");
      listeRichtung = "ab".equals(Json.str(r, "richtung")) ? "ab" : "auf";
      listeFilter.clear();
      for (Map.Entry<String, Object> x : Json.obj(r.get("filter")).entrySet()) {
         String w = x.getValue() == null ? "" : String.valueOf(x.getValue());
         if (!w.isEmpty()) listeFilter.put(x.getKey(), w);
      }
   }

   /** Geänderte Sortierung/Filter: neu laden und beim Dienst merken. / changed sorting/filters: reload and remember. */
   void listeGeaendert() {
      listeGrenze = 100;
      akkusLaden(false, true);
   }

   void filterSetzen(String k, String w) {
      if (w == null || w.isEmpty()) listeFilter.remove(k);
      else listeFilter.put(k, w);
   }

   /** Bedienleiste: Sortieren nach + auf/ab, Knopf „Filter“ mit aufklappbarem Bereich. / sort bar and filter area. */
   void filterAufbauen() {
      LinearLayout b = akkuFilterBereich;
      b.removeAllViews();
      List<String> sortTexte = new ArrayList<>();
      for (String x : SORT) sortTexte.add(T.k("liste." + x));
      Spinner sort = auswahl(sortTexte, java.util.Arrays.asList(SORT).indexOf(listeSort));
      Button richtung = Ui.knopf(this, "auf".equals(listeRichtung) ? "▲ " + T.k("liste.aufsteigend") : "▼ " + T.k("liste.absteigend"), null);
      richtung.setOnClickListener(v -> {
         listeRichtung = "auf".equals(listeRichtung) ? "ab" : "auf";
         filterAufbauen();
         listeGeaendert();
      });
      TextView st = Ui.klein(this, T.k("liste.sortieren"));
      b.addView(st);
      LinearLayout z = new LinearLayout(this);
      z.addView(sort, new LinearLayout.LayoutParams(0, -2, 3));
      z.addView(richtung, new LinearLayout.LayoutParams(0, -2, 2));
      b.addView(z);
      // Neue Sortierung nur bei echter Änderung laden (Spinner meldet auch die Erstauswahl).
      // reload only on a real change of the sort order (the spinner also reports the initial selection).
      sort.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
         public void onItemSelected(android.widget.AdapterView<?> a, View v, int pos, long id) {
            if (SORT[pos].equals(listeSort)) return;
            listeSort = SORT[pos];
            listeGeaendert();
         }
         public void onNothingSelected(android.widget.AdapterView<?> a) {}
      });
      int aktiv = listeFilter.size() - (listeFilter.containsKey("herkunft") && "eigen".equals(listeFilter.get("herkunft")) ? 1 : 0);
      Button fk = Ui.knopf(this, (filterOffen ? "▾ " : "▸ ") + T.k("liste.filter") + (aktiv > 0 ? " (" + aktiv + ")" : ""), v -> {
         filterOffen = !filterOffen;
         filterAufbauen();
      });
      LinearLayout fz = new LinearLayout(this);
      fz.addView(fk, new LinearLayout.LayoutParams(0, -2, 1));
      if (aktiv > 0) fz.addView(Ui.knopf(this, T.k("knopf.filter_zuruecksetzen"), v -> {
         listeFilter.clear();
         filterAufbauen();
         listeGeaendert();
      }), new LinearLayout.LayoutParams(0, -2, 1));
      b.addView(fz);
      // Freitext immer sichtbar / free text always visible
      EditText suche = Ui.feld(this, T.k("liste.suche"), listeFilter.getOrDefault("suche", ""), false);
      suche.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
      suche.setOnEditorActionListener((v, a, ev) -> {
         filterSetzen("suche", suche.getText().toString().trim());
         listeGeaendert();
         return true;
      });
      b.addView(suche, new LinearLayout.LayoutParams(-1, -2));
      if (!filterOffen) return;
      LinearLayout f = Ui.spalte(this);
      int p = Ui.dp(this, 8);
      f.setPadding(p, 0, p, p);
      b.addView(f);
      Map<String, Object> aw = listeAuswahl == null ? Json.map() : listeAuswahl;
      // Chemie / chemistry
      List<String> chT = new ArrayList<>(), chW = new ArrayList<>();
      chT.add(T.k("liste.alle"));
      chW.add("");
      for (Object o : Json.arr(aw.get("chemie"))) {
         Map<String, Object> c = Json.obj(o);
         chT.add(Json.str(c, "name"));
         chW.add(Json.str(c, "name"));
      }
      filterAuswahl(f, T.k("liste.f_chemie"), "chemie", chT, chW);
      // Akkutyp / battery type
      List<String> tyT = new ArrayList<>(), tyW = new ArrayList<>();
      tyT.add(T.k("liste.alle"));
      tyW.add("");
      for (Object o : Json.arr(aw.get("akkutypen"))) {
         Map<String, Object> c = Json.obj(o);
         tyT.add(Json.str(c, "name"));
         tyW.add(Json.str(c, "id"));
      }
      filterAuswahl(f, T.k("liste.f_akkutyp"), "akkutyp", tyT, tyW);
      filterFest(f, T.k("liste.f_zustand"), "zustand", F_ZUSTAND);
      filterFest(f, T.k("liste.f_faellig"), "faellig", F_FAELLIG);
      filterFest(f, T.k("liste.f_im_geraet"), "im_geraet", F_IM_GERAET);
      filterFest(f, T.k("liste.f_herkunft"), "herkunft", F_HERKUNFT);
      CheckBox aus = new CheckBox(this);
      aus.setText(T.k("liste.f_ausgemustert"));
      aus.setChecked("1".equals(listeFilter.get("ausgemustert")));
      aus.setOnCheckedChangeListener((x, an) -> { filterSetzen("ausgemustert", an ? "1" : ""); listeGeaendert(); });
      f.addView(aus);
      // Einsatzort mit Vorschlägen („-“ = ohne) / place of use with suggestions ("-" = without)
      List<String> orte = new ArrayList<>();
      orte.add("-");
      for (Object o : Json.arr(aw.get("einsatzorte"))) orte.add(String.valueOf(o));
      AutoCompleteTextView ort = vorschlagFeld(orte, listeFilter.getOrDefault("einsatzort", ""),
            T.k("einsatzort.beispiel") + (T.deutsch() ? " · „-“ = " : " · \"-\" = ") + T.k("liste.f_ohne_einsatzort"));
      ort.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);
      ort.setOnItemClickListener((a, v, pos, id) -> { filterSetzen("einsatzort", ort.getText().toString().trim()); listeGeaendert(); });
      ort.setOnEditorActionListener((v, a, ev) -> { filterSetzen("einsatzort", ort.getText().toString().trim()); listeGeaendert(); return true; });
      beschriftet(f, T.k("liste.f_einsatzort"), ort);
      f.addView(Ui.klein(this, T.k("liste.gemerkt")));
   }

   /** Filter-Auswahlliste mit Texten und Werten. / filter spinner with texts and values. */
   void filterAuswahl(LinearLayout ziel, String titel, String schluessel, List<String> texte, List<String> werte) {
      int i = Math.max(0, werte.indexOf(listeFilter.getOrDefault(schluessel, "")));
      Spinner s = auswahl(texte, i);
      beschriftet(ziel, titel, s);
      s.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
         public void onItemSelected(android.widget.AdapterView<?> a, View v, int pos, long id) {
            String w = werte.get(pos);
            if (w.equals(listeFilter.getOrDefault(schluessel, ""))) return;
            filterSetzen(schluessel, w);
            listeGeaendert();
         }
         public void onNothingSelected(android.widget.AdapterView<?> a) {}
      });
   }

   void filterFest(LinearLayout ziel, String titel, String schluessel, String[][] werte) {
      List<String> t = new ArrayList<>(), w = new ArrayList<>();
      for (String[] x : werte) { t.add(T.k(x[1])); w.add(x[0]); }
      if ("herkunft".equals(schluessel) && !listeFilter.containsKey("herkunft")) {
         // Vorgabe des Dienstes: eigen / service default: own
         Spinner s = auswahl(t, 0);
         beschriftet(ziel, titel, s);
         // Position 0 ist die Vorgabe des Dienstes – erst eine andere Wahl setzt den Filter.
         // position 0 is the service default – only another choice sets the filter.
         s.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            public void onItemSelected(android.widget.AdapterView<?> a, View v, int pos, long id) {
               if (pos == 0) return;
               filterSetzen(schluessel, w.get(pos));
               listeGeaendert();
            }
            public void onNothingSelected(android.widget.AdapterView<?> a) {}
         });
         return;
      }
      filterAuswahl(ziel, titel, schluessel, t, w);
   }

   /** Zeilen der Akkuliste: Zustandsfarbe, % Nenn, Einsatzort, im Gerät, Fälligkeit. / list rows. */
   void listeZeigen(LinearLayout liste, Map<String, Object> r) {
      liste.removeAllViews();
      List<Object> l = Json.arr(r.get("akkus"));
      int gesamt = (int) Json.num(r, "gesamt", l.size());
      akkuAnzahl.setText(T.k("liste.anzahl", "anzahl", l.size(), "gesamt", gesamt));
      if (l.isEmpty()) liste.addView(Ui.klein(this, T.k("liste.leer")));
      for (Object o : l) liste.addView(akkuZeile(Json.obj(o), false));
      if (gesamt > l.size()) {
         liste.addView(Ui.knopf(this, T.k("knopf.mehr"), v -> {
            listeGrenze += 200;
            akkusLaden(false);
         }), new LinearLayout.LayoutParams(-1, -2));
      }
   }

   /** Eine Akkuzeile (auch in der Auswertung). / one battery row (also in the analysis). */
   View akkuZeile(Map<String, Object> a, boolean mitLetztem) {
      String n = Json.str(a, "nummer");
      Map<String, Object> ge = Json.obj(a.get("gesundheit"));
      int farbe = Ui.gesundheitFarbe(this, ge.get("stufe"), Json.bool(ge, "keine_daten") || a.get("gesundheit") == null);
      LinearLayout k = Ui.karte(this, farbe);
      LinearLayout kz = new LinearLayout(this);
      kz.setGravity(android.view.Gravity.CENTER_VERTICAL);
      String name = Json.str(a, "bezeichnung");
      TextView kopf = Ui.text(this, n + "  " + Json.str(a, "vorlage") + (name.isEmpty() ? "" : " – " + name));
      kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      kz.addView(kopf, new LinearLayout.LayoutParams(0, -2, 1));
      Object pz = a.get("zustand_prozent");
      String marke = Ui.gesundheitSymbol(ge.get("stufe")) + " " + (pz instanceof Number ? ((Number) pz).intValue() + " %"
            : Json.str(ge, "wort").isEmpty() ? "–" : Json.str(ge, "wort"));
      kz.addView(Ui.marke(this, marke, farbe));
      k.addView(kz);
      StringBuilder z = new StringBuilder();
      z.append(Json.str(a, "chemie")).append(" · ").append(T.zellen(Json.str(a, "zellen")))
            .append(" · ").append(T.zahl(Json.num(a, "cnenn_ah", 0), 2)).append(" Ah");
      if (a.get("ri_mohm") instanceof Number) z.append(" · Ri ").append(T.zahl(Json.num(a, "ri_mohm", 0), 0)).append(" mΩ");
      if (a.get("zyklen") instanceof Number && Json.num(a, "zyklen", 0) > 0)
         z.append(" · ").append(T.k("liste.zyklen")).append(" ").append((int) Json.num(a, "zyklen", 0));
      if (Json.bool(a, "gast")) z.append(" · ").append(T.k("liste.gast"));
      if (Json.bool(a, "ausgemustert")) z.append(" · ").append(T.k("liste.ausgemustert"));
      if (Json.bool(a, "flachkopf")) z.append(" · ").append(T.k("flachkopf.marke"));   // Mac-App 0.9.3 / 0.9.3
      k.addView(Ui.klein(this, z.toString()));
      String ort = Json.str(a, "einsatzort");
      Map<String, Object> ig = a.get("im_geraet") == null ? null : Json.obj(a.get("im_geraet"));
      if (ig != null && "ladegeraet".equals(Json.str(ig, "art"))) {
         int code = (int) Json.num(ig, "statuscode", 1);
         TextView t = Ui.klein(this, Ui.zustandSymbol(code) + " " + T.k("liste.im_ladegeraet", "ort",
               T.k("meldungstext.kanal_titel", "geraet", Json.str(ig, "geraet"), "kanal", Json.str(ig, "kanal"))));
         t.setTextColor(Ui.zustandFarbe(this, code));
         t.setAlpha(1f);
         k.addView(t);
      } else if (ig != null && "einsatz".equals(Json.str(ig, "art"))) {
         k.addView(Ui.klein(this, "📍 " + T.k("liste.im_einsatzgeraet", "geraet", Json.str(ig, "geraet")
               + (Json.str(ig, "standort").isEmpty() ? "" : " (" + Json.str(ig, "standort") + ")"))));
      } else if (!ort.isEmpty()) {
         k.addView(Ui.klein(this, "📍 " + T.k("begriffe.einsatzort") + ": " + ort));
      }
      if (a.get("faellig") != null) {
         Map<String, Object> f = Json.obj(a.get("faellig"));
         TextView t = Ui.klein(this, "⏰ " + Json.str(f, "aufgabe") + (Json.str(f, "text").isEmpty() ? "" : ": " + Json.str(f, "text")));
         t.setTextColor(Ui.faelligFarbe(this, Json.str(f, "art")));
         t.setAlpha(1f);
         k.addView(t);
      }
      if (mitLetztem && !Json.str(a, "letzte_nutzung").isEmpty()) {
         k.addView(Ui.text(this, T.k("liste.letzter") + ": " + Json.str(a, "letzte_nutzung").replace('T', ' ')
               + (Json.str(a, "letztes_programm").isEmpty() ? "" : " · " + Json.str(a, "letztes_programm"))));
      }
      k.setOnClickListener(v -> akkuOeffnen(n));
      return k;
   }

   /** Nummer/Etikett suchen (über /scan) und das Akku-Detail öffnen. / look up and open the battery detail. */
   void akkuSuchen(String eingabe) {
      if (eingabe.isEmpty()) return;
      Api api = e.api();
      hintergrund(() -> api.scan(eingabe), r -> {
         if (!"akku".equals(Json.str(r, "art"))) {
            status(T.k("app_akkus.nicht_gefunden", "eingabe", Json.str(r, "eingabe"))
                  + (Json.str(r, "meldung").isEmpty() ? "" : " – " + Json.str(r, "meldung")), true);
            return;
         }
         akkuOeffnen(Json.str(r, "nummer"));
      });
   }

   /** 0.90: Akku-Detail (eigenes Fenster). / battery detail (own window). */
   void akkuOeffnen(String nr) {
      merkeGesucht(nr);
      startActivity(new Intent(this, AkkuActivity.class).putExtra("nummer", nr));
   }

   static final String[] AKKUTYPEN = {"nicd_nimh", "blei", "nicd", "nimh", "liion", "lipo", "lifepo4", "li435",
         "nizn", "agm", "lto", "naion", "eneloop", "ram"};

   /** Chemie-Name zur Gerätezahl aus dem Katalog (chemie.*). / chemistry name for the device number. */
   static String akkutypName(String nr) {
      try {
         int i = Integer.parseInt(nr);
         return i >= 0 && i < AKKUTYPEN.length ? T.k("chemie." + AKKUTYPEN[i]) : nr;
      } catch (NumberFormatException x) {
         return nr;
      }
   }

   void merkeGesucht(String nr) {
      List<String> l = new ArrayList<>();
      l.add(nr);
      for (String s : e.zuletztGescannt().split(",")) if (!s.isEmpty() && !s.equals(nr) && l.size() < 8) l.add(s);
      e.zuletztGescannt(String.join(",", l));
   }

   // ------------------------------------------------------------------ 0.90: Wo steckt …? / where is …?
   /** „Wo steckt Akku X?“ und „Was steckt in Y?“ in einem Feld (Nummer, Etikett-Scan oder Ort/Gerät).
    *  "where is battery X?" and "what is in Y?" in one field (number, label scan or place/appliance). */
   void woZeigen(String text) {
      unterseiteBeginnen("wo", T.k("einsatzort.wo_ist") + " / " + T.k("einsatzort.was_steckt"));
      inhalt.addView(Ui.klein(this, T.k("app_akkus.akkunummer_eingeben_scannen_ort")));
      List<String> orte = new ArrayList<>();
      AutoCompleteTextView feld = vorschlagFeld(orte, text, T.k("einsatzort.beispiel"));
      feld.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
      inhalt.addView(feld, new LinearLayout.LayoutParams(-1, -2));
      LinearLayout erg = Ui.spalte(this);
      Runnable suchen = () -> woSuchen(feld.getText().toString().trim(), erg);
      feld.setOnEditorActionListener((v, a, ev) -> { suchen.run(); return true; });
      feld.setOnItemClickListener((a, v, p, id) -> suchen.run());
      inhalt.addView(Ui.zeile(this, Ui.knopf(this, T.k("knopf.suchen"), v -> suchen.run()),
            Ui.knopf(this, T.k("knopf.scannen"), v -> scannen(SCAN_WO))));
      inhalt.addView(erg);
      Api api = e.api();
      hintergrund(api::einsatzorte, l -> {
         ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_dropdown_item_1line);
         for (Object o : l) ad.add(String.valueOf(o));
         feld.setAdapter(ad);
      });
      if (!text.isEmpty()) suchen.run();
   }

   void woSuchen(String text, LinearLayout erg) {
      if (text.isEmpty()) return;
      Api api = e.api();
      erg.removeAllViews();
      erg.addView(Ui.klein(this, T.k("allgemein.laden")));
      hintergrund(() -> api.wo(text), r -> {
         erg.removeAllViews();
         if (r.get("akku") != null) {
            Map<String, Object> a = Json.obj(r.get("akku"));
            String nr = Json.str(a, "nummer");
            LinearLayout k = Ui.karte(this, Ui.BLAU);
            TextView kopf = Ui.text(this, T.k("detail.titel", "nummer", nr) + (Json.str(a, "bezeichnung").isEmpty() ? ""
                  : " – " + Json.str(a, "bezeichnung")));
            kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            k.addView(kopf);
            String ort = Json.str(a, "einsatzort");
            if (!Json.str(a, "einsatzgeraet").isEmpty()) ort = Json.str(a, "einsatzgeraet") + (ort.isEmpty() ? "" : " – " + ort);
            Map<String, Object> ig = a.get("im_geraet") == null ? null : Json.obj(a.get("im_geraet"));
            if (ig != null && "ladegeraet".equals(Json.str(ig, "art"))) {
               k.addView(Ui.text(this, T.k("liste.im_ladegeraet", "ort",
                     T.k("meldungstext.kanal_titel", "geraet", Json.str(ig, "geraet"), "kanal", Json.str(ig, "kanal")))));
            }
            k.addView(Ui.text(this, ort.isEmpty() ? T.k("einsatzort.kein_ort") : T.k("einsatzort.ort_von", "nummer", nr, "ort", ort)));
            k.setOnClickListener(v -> akkuOeffnen(nr));
            erg.addView(k);
         }
         List<Object> orte = Json.arr(r.get("orte"));
         for (Object o : orte) {
            Map<String, Object> x = Json.obj(o);
            List<Object> akkus = Json.arr(x.get("akkus"));
            LinearLayout k = Ui.karte(this, Ui.GRAU);
            TextView kopf = Ui.text(this, akkus.isEmpty() ? T.k("einsatzort.leer_ort", "ort", Json.str(x, "ort"))
                  : T.k("einsatzort.treffer", "ort", Json.str(x, "ort"), "anzahl", akkus.size()));
            kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            k.addView(kopf);
            for (Object ao : akkus) {
               Map<String, Object> a = Json.obj(ao);
               String nr = Json.str(a, "nummer");
               TextView t = Ui.text(this, "• " + T.k("detail.titel", "nummer", nr)
                     + (Json.str(a, "bezeichnung").isEmpty() ? "" : " – " + Json.str(a, "bezeichnung")) + " ›");
               t.setTextColor(Ui.BLAU);
               t.setMinHeight(Ui.dp(this, 40));
               t.setGravity(android.view.Gravity.CENTER_VERTICAL);
               t.setOnClickListener(v -> akkuOeffnen(nr));
               k.addView(t);
            }
            erg.addView(k);
         }
         if (r.get("akku") == null && orte.isEmpty()) erg.addView(Ui.text(this, T.k("einsatzort.leer_ort", "ort", text)));
      });
   }

   // ------------------------------------------------------------------ 0.90: Auswertung / analysis
   /** Schlichter Reiter „Auswertung“: die zuletzt benutzten Akkus mit letztem Vorgang (Liste sortiert nach „letzter
    *  Vorgang“, ohne die gemerkte Ansicht zu ändern); Antippen öffnet das Akku-Detail mit Vorgängen und Kurve. Die
    *  ausführliche Auswertung (Statistik, Vergleich, CSV) bleibt am Desktop.
    *  plain "analysis" tab: most recently used batteries with their last process; tap opens the detail with processes
    *  and curve. The full analysis (statistics, comparison, CSV) stays on the desktop. */
   void auswertung() {
      inhalt.addView(Ui.titel(this, T.k("app_auswertung.zuletzt_benutzte_akkus")));
      inhalt.addView(Ui.klein(this, T.k("app_auswertung.antippen_zeigt_vorgaenge_kurve")));
      LinearLayout l = Ui.spalte(this);
      inhalt.addView(l);
      l.addView(Ui.klein(this, T.k("allgemein.laden")));
      Api api = e.api();
      hintergrund(() -> api.akkuListe("sort=letzter&richtung=ab&herkunft=alle&grenze=30", false, false), r -> {
         l.removeAllViews();
         int n = 0;
         for (Object o : Json.arr(r.get("akkus"))) {
            Map<String, Object> a = Json.obj(o);
            if (Json.str(a, "letzte_nutzung").isEmpty()) continue;
            l.addView(akkuZeile(a, true));
            n++;
         }
         if (n == 0) l.addView(Ui.text(this, T.k("detail.keine_vorgaenge")));
      });
   }

   // ------------------------------------------------------------------ App 0.88: Akku anlegen / create battery
   private boolean anlegenOffen;
   private String anlegenTypId;                    // gewählter Akkutyp (Vorlage-ID) / chosen battery type (id)
   private Spinner anlegenFlachkopf;               // Mac-App 0.9.3: wie Akkutyp / ja / nein – like type / yes / no

   /** App 0.88: Seite „Akku anlegen“ im Reiter Akkus: 1. Akkutyp wählen oder neu anlegen, 2. Akku anlegen, danach
    *  je nach Einstellung am Mac „Etikett drucken?“. waehleTyp = diesen Typ gleich wählen (nach „Neuer Akkutyp“).
    *  0.88: page "create battery" in the batteries tab: 1. choose or create a type, 2. create the battery, then
    *  "print label?" depending on the setting on the Mac. waehleTyp = select this type at once. */
   void akkuAnlegenZeigen(String waehleTyp) {
      if (waehleTyp != null) anlegenTypId = waehleTyp;
      unterseiteBeginnen("", T.k("nav.akku_anlegen"));
      anlegenOffen = true;
      LinearLayout bereich = Ui.spalte(this);
      inhalt.addView(bereich);
      bereich.addView(Ui.klein(this, T.k("allgemein.laden")));
      Api api = e.api();
      hintergrund(api::akkuAuswahl, a -> {
         bereich.removeAllViews();
         if (a == null) {
            bereich.addView(Ui.text(this, T.k("app_anlegen.dieser_dienst_kann_noch")));
            return;
         }
         anlegenAufbauen(bereich, a);
      });
   }

   /** Einzeilige Beschreibung eines Akkutyps (Chemie · Zellen · Ah · Hersteller …).
    *  one-line description of a battery type (chemistry · cells · Ah · manufacturer …). */
   static String typZeile(Map<String, Object> t) {
      StringBuilder b = new StringBuilder();
      // Mac-App 0.9.1: Einzahl/Mehrzahl über T.zellen („1 Zelle“ statt „1 Zellen“) / singular/plural via T.zellen
      b.append(Json.str(t, "akkutyp_name")).append(" · ").append(T.zellen(Json.str(t, "zellen")))
            .append(" · ").append(T.zahl(Json.num(t, "cnenn", 0), 2)).append(" Ah");
      for (String k : new String[]{"hersteller", "typbez", "bauform"}) {
         if (!Json.str(t, k).isEmpty()) b.append(" · ").append(Json.str(t, k));
      }
      if (Json.bool(t, "flachkopf")) b.append(" · ").append(T.k("flachkopf.marke"));   // Mac-App 0.9.3 / 0.9.3
      return b.toString();
   }

   void anlegenAufbauen(LinearLayout bereich, Map<String, Object> a) {
      if (!Json.bool(a, "darf_anlegen")) {
         TextView t = Ui.text(this, T.k("app_anlegen.anlegen_ist_diesem_zugang"));
         t.setTextColor(Ui.ROT);
         bereich.addView(t);
         return;
      }
      final List<Object> typen = Json.arr(a.get("typen"));
      if (anlegenTypId != null) {
         boolean da = false;
         for (Object o : typen) da |= anlegenTypId.equals(Json.str(Json.obj(o), "id"));
         if (!da) anlegenTypId = null;
      }
      // ---- 1. Akkutyp / battery type
      bereich.addView(Ui.titel(this, T.k("app_anlegen.t_1_akkutyp_waehlen")));
      bereich.addView(Ui.grosserKnopf(this, T.k("app_anlegen.neuen_akkutyp_anlegen"), Ui.GRUEN,
            v -> typDialog(a)), new LinearLayout.LayoutParams(-1, -2));
      EditText filter = Ui.feld(this, T.k("app_anlegen.akkutyp_suchen_name_hersteller"), "", false);
      if (typen.size() > 6) bereich.addView(filter, new LinearLayout.LayoutParams(-1, -2));
      LinearLayout liste = Ui.spalte(this);
      bereich.addView(liste);
      // ---- 2. Akku / battery
      bereich.addView(Ui.titel(this, T.k("app_anlegen.t_2_akku_anlegen")));
      TextView gewaehlt = Ui.text(this, "");
      gewaehlt.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      bereich.addView(gewaehlt);
      Runnable[] zeichnen = new Runnable[1];
      zeichnen[0] = () -> {
         typListe(liste, typen, filter.getText().toString(), gewaehlt, zeichnen[0]);
      };
      filter.addTextChangedListener(new android.text.TextWatcher() {
         public void beforeTextChanged(CharSequence s, int st, int c, int n) {}
         public void onTextChanged(CharSequence s, int st, int c, int n) {}
         public void afterTextChanged(android.text.Editable s) { zeichnen[0].run(); }
      });
      zeichnen[0].run();
      String vor = Json.str(a, "naechste_nummer");
      EditText nummer = Ui.feld(this, vor.isEmpty() ? "" : T.k("app_anlegen.leer", "nummer", vor), "", false);
      beschriftet(bereich, vor.isEmpty() ? T.k("app_anlegen.nummer_leer_niedrigste_freie")
            : T.k("app_anlegen.nummer_leer_niedrigste_freie_2", "nummer", vor), nummer);
      EditText bez = Ui.feld(this, T.k("app_anlegen.taschenlampe_keller"), "", false);
      beschriftet(bereich, T.k("app_anlegen.bezeichnung_optional"), bez);
      // Mac-App 0.9.3: Flachkopf am Akku (Vorgabe: wie Akkutyp) / flat top on the battery (default: like the type)
      anlegenFlachkopf = new Spinner(this);
      List<String> fkNamen = new ArrayList<>();
      fkNamen.add(T.k("flachkopf.erben_kurz"));
      fkNamen.add(T.k("flachkopf.ja"));
      fkNamen.add(T.k("flachkopf.nein"));
      ArrayAdapter<String> fka = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, fkNamen);
      fka.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      anlegenFlachkopf.setAdapter(fka);
      beschriftet(bereich, T.k("flachkopf.merkmal"), anlegenFlachkopf);
      EditText herkunft = Ui.feld(this, T.k("app_anlegen.kauf_geschenk_aus_geraet"), "", false);
      beschriftet(bereich, T.k("app_anlegen.herkunft_optional"), herkunft);
      EditText kauf = Ui.feld(this, T.k("app_anlegen.jjjj_mm_tt"), "", false);
      Button kaufWahl = Ui.knopf(this, T.k("app_anlegen.datum"), v -> datumWaehlen(kauf));
      TextView kaufTitel = Ui.klein(this, T.k("app_anlegen.kaufdatum_optional"));
      kaufTitel.setPadding(0, Ui.dp(this, 8), 0, 0);
      bereich.addView(kaufTitel);
      LinearLayout kz = new LinearLayout(this);
      kz.addView(kauf, new LinearLayout.LayoutParams(0, -2, 2));
      kz.addView(kaufWahl, new LinearLayout.LayoutParams(0, -2, 1));
      bereich.addView(kz);
      // Etikett-Hinweis vorab / label note in advance
      Map<String, Object> et = Json.obj(a.get("etikett"));
      String frage = Json.str(et, "frage");
      if ("nie".equals(frage)) {
         bereich.addView(Ui.klein(this, T.k("app_anlegen.etikett_nach_anlegen_nein")));
      } else if (!Json.bool(et, "moeglich")) {
         TextView h = Ui.klein(this, T.k("app_anlegen.etikett_drucken_geht_hier") + Json.str(et, "grund"));
         h.setTextColor(Ui.GELB);
         bereich.addView(h);
      }
      TextView erg = Ui.text(this, "");
      LinearLayout nachher = Ui.spalte(this);
      Button anlegen = Ui.grosserKnopf(this, T.k("nav.akku_anlegen"), Ui.GRUEN, null);
      anlegen.setOnClickListener(v -> akkuNeuSenden(anlegen, nummer, bez, herkunft, kauf, erg, nachher));
      LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
      lp.setMargins(0, Ui.dp(this, 12), 0, 0);
      bereich.addView(anlegen, lp);
      bereich.addView(erg);
      bereich.addView(nachher);
      // Sammel-Warteschlange (Rollen mit zwei Etiketten je Seite) / collect queue
      if (Json.bool(et, "moeglich") && Json.num(et, "warteschlange", 0) > 0) {
         bereich.addView(Ui.titel(this, T.k("app_anlegen.gesammelte_etiketten")));
         bereich.addView(Ui.text(this, T.k("app_anlegen.warteschlange", "anzahl", Json.str(et, "warteschlange"))));
         bereich.addView(Ui.zeile(this,
               Ui.knopf(this, T.k("app_anlegen.jetzt_drucken"), v -> warteschlangeDruckenFragen()),
               Ui.knopf(this, T.k("app_anlegen.leeren"), v -> new AlertDialog.Builder(this)
                     .setTitle(T.k("app_anlegen.warteschlange_leeren"))
                     .setMessage(T.k("app_anlegen.gesammelten_etiketten_werden_verworf"))
                     .setPositiveButton(T.k("app_anlegen.leeren_2"), (d, w) -> {
                        Api api = e.api();
                        hintergrundDialog(api::warteschlangeLeeren, r -> {
                           Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_LONG).show();
                           if (anlegenOffen) akkuAnlegenZeigen(null);
                        }, T.k("app_anlegen.nicht_geleert"));
                     })
                     .setNegativeButton(T.k("knopf.abbrechen"), null).show())));
      }
   }

   /** Akkutypen als antippbare Karten (gewählter blau), höchstens 60 Treffer. / types as tappable cards, max. 60. */
   void typListe(LinearLayout liste, List<Object> typen, String filter, TextView gewaehlt, Runnable neu) {
      liste.removeAllViews();
      String[] woerter = filter.trim().toLowerCase().split("\\s+");
      int n = 0, treffer = 0;
      gewaehlt.setText(T.k("app_anlegen.noch_kein_akkutyp_gewaehlt"));
      gewaehlt.setTextColor(Ui.GELB);
      for (Object o : typen) {
         Map<String, Object> t = Json.obj(o);
         String id = Json.str(t, "id");
         boolean gew = id.equals(anlegenTypId);
         if (gew) {
            gewaehlt.setText(T.k("begriffe.akkutyp") + ": " + Json.str(t, "name") + "\n" + typZeile(t));
            gewaehlt.setTextColor(Ui.BLAU);
         }
         String such = (Json.str(t, "name") + " " + typZeile(t) + " " + Json.str(t, "kennung")).toLowerCase();
         boolean passt = true;
         for (String w : woerter) passt &= w.isEmpty() || such.contains(w);
         if (!passt && !gew) continue;
         treffer++;
         if (n >= 60 && !gew) continue;
         n++;
         LinearLayout k = Ui.karte(this, gew ? Ui.BLAU : Ui.GRAU);
         TextView kopf = Ui.text(this, (gew ? "✓ " : "") + Json.str(t, "name"));
         kopf.setTextSize(17);
         if (gew) kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
         k.addView(kopf);
         k.addView(Ui.klein(this, typZeile(t)));
         k.setMinimumHeight(Ui.dp(this, 56));
         k.setOnClickListener(v -> { anlegenTypId = id; neu.run(); });
         liste.addView(k);
      }
      if (typen.isEmpty()) liste.addView(Ui.klein(this, T.k("app_anlegen.noch_keine_akkutypen_zuerst")));
      else if (treffer == 0) liste.addView(Ui.klein(this, T.k("app_anlegen.kein_akkutyp_passt_zur")));
      else if (treffer > n) liste.addView(Ui.klein(this, T.k("app_anlegen.weitere_suche_eingrenzen", "anzahl", treffer - n)));
   }

   /** „Akku anlegen“ senden – Knopf bis zur Antwort gesperrt (Doppeltipp), Ablehnung (400 doppelte Nummer, 403
    *  Recht fehlt) als Dialog mit dem Text des Dienstes; danach Etikett je nach Einstellung.
    *  send "create battery" – button disabled until the answer, refusal as a dialog; then label as configured. */
   void akkuNeuSenden(Button knopf, EditText nummer, EditText bez, EditText herkunft, EditText kauf, TextView erg,
                      LinearLayout nachher) {
      if (anlegenTypId == null) {
         erg.setText(T.k("app_anlegen.zuerst_akkutyp_waehlen_neu"));
         erg.setTextColor(Ui.ROT);
         return;
      }
      String k = kauf.getText().toString().trim();
      if (!k.isEmpty() && !k.matches("\\d{4}-\\d{2}-\\d{2}")) {
         erg.setText(T.k("app_anlegen.kaufdatum_als_jjjj_mm"));
         erg.setTextColor(Ui.ROT);
         return;
      }
      if (!laufend.add("akkuneu")) return;
      knopf.setEnabled(false);
      erg.setText(T.k("app_anlegen.lege"));
      erg.setTextColor(Color.GRAY);
      Map<String, Object> d = Json.map("vorlage_id", Long.parseLong(anlegenTypId));
      wennNichtLeer(d, "nummer", nummer);
      wennNichtLeer(d, "bezeichnung", bez);
      wennNichtLeer(d, "herkunft", herkunft);
      wennNichtLeer(d, "kaufdatum", kauf);
      if (anlegenFlachkopf != null && anlegenFlachkopf.getSelectedItemPosition() > 0)   // Mac-App 0.9.3
         d.put("flachkopf", anlegenFlachkopf.getSelectedItemPosition() == 1 ? "1" : "0");
      Api api = e.api();
      netz.execute(() -> {
         Map<String, Object> r = null;
         String fehlerText = null;
         try {
            r = api.akkuNeu(d);
         } catch (Exception x) {
            fehlerText = x.getMessage() == null ? x.toString() : x.getMessage();
            if (x instanceof Api.Fehler && ((Api.Fehler) x).code == 401) fehlerText = T.k("app_anlegen.nicht_angemeldet_anmeldung_abgelaufe");
         }
         final Map<String, Object> rr = r;
         final String f = fehlerText;
         ui.post(() -> {
            laufend.remove("akkuneu");
            knopf.setEnabled(true);
            if (isFinishing()) return;
            if (f != null) {
               erg.setText(f);
               erg.setTextColor(Ui.ROT);
               new AlertDialog.Builder(this).setTitle(T.k("app_lotse.nicht_angelegt"))
                     .setMessage(f).setPositiveButton("OK", null).show();
               return;
            }
            String nr = Json.str(rr, "nummer");
            erg.setText(Json.str(rr, "meldung").isEmpty() ? T.k("app_anlegen.akku_angelegt", "nummer", nr)
                  : Json.str(rr, "meldung"));
            erg.setTextColor(Ui.GRUEN);
            nummer.setText("");
            bez.setText("");
            nachher.removeAllViews();
            nachher.addView(Ui.zeile(this,
                  Ui.knopf(this, T.k("detail.titel", "nummer", nr) + " ›", v -> akkuOeffnen(nr)),
                  Ui.knopf(this, T.k("app_anlegen.zur_akkuliste"), v -> reiterZeigen("akkus"))));
            // nächste freie Nummer neu holen / fetch the next free number again
            hintergrund(api::akkuAuswahl, a2 -> {
               if (a2 == null) return;
               String vor = Json.str(a2, "naechste_nummer");
               nummer.setHint(vor.isEmpty() ? "" : T.k("app_anlegen.leer", "nummer", vor));
            });
            etikettNachAnlegen(nr, Json.obj(rr.get("etikett")));
         });
      });
   }

   /** Nach dem Anlegen: frage = fragen → Dialog „Etikett drucken?“, immer → gleich drucken (Druckerwahl nur bei
    *  mehreren Druckern), nie → nichts. Geht Drucken nicht (moeglich false): Hinweis mit Grund, kein Druckknopf.
    *  after creating: ask / always (printer choice only with several printers) / never; not possible → note only. */
   void etikettNachAnlegen(String nr, Map<String, Object> et) {
      String frage = Json.str(et, "frage");
      if ("nie".equals(frage) || frage.isEmpty()) return;
      if (!Json.bool(et, "moeglich")) {
         hinweis(T.k("begriffe.etikett"), T.k("app_anlegen.akku_ist_angelegt_etikett", "nummer", nr,
               "grund", Json.str(et, "grund")));
         return;
      }
      etikettDialog(nr, Json.str(et, "ungerade"), (int) Json.num(et, "warteschlange", 0), "immer".equals(frage));
   }

   void warteschlangeDruckenFragen() {
      Api api = e.api();
      hintergrundDialog(api::drucker, liste -> {
         if (liste.isEmpty()) {
            Toast.makeText(this, T.k("app_anlegen.kein_drucker_eingerichtet"), Toast.LENGTH_LONG).show();
            return;
         }
         Spinner dr = druckerWahl(liste);
         LinearLayout l = Ui.spalte(this);
         int p = Ui.dp(this, 16);
         l.setPadding(p, p, p, 0);
         l.addView(Ui.klein(this, T.k("app_allgemein.drucker")));
         l.addView(dr, new LinearLayout.LayoutParams(-1, -2));
         new AlertDialog.Builder(this).setTitle(T.k("app_anlegen.gesammelte_etiketten_drucken")).setView(l)
               .setPositiveButton(T.k("app_anlegen.drucken"), (d, w) -> {
                  if (!laufend.add("warteschlange")) return;
                  String name = druckerGewaehlt(dr, liste);
                  hintergrundDialog(() -> {
                     try { return api.warteschlangeDrucken(name); }
                     finally { ui.post(() -> laufend.remove("warteschlange")); }
                  }, r -> {
                     Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_LONG).show();
                     if (anlegenOffen) akkuAnlegenZeigen(null);
                  }, T.k("app_allgemein.nicht_gedruckt"));
               })
               .setNegativeButton(T.k("knopf.abbrechen"), null).show();
      }, T.k("app_anlegen.drucken_nicht_moeglich"));
   }

   /** Neuen Akkutyp anlegen (Dialog); der Dialog bleibt bei Fehlern offen. / create a type; stays open on errors. */
   void typDialog(Map<String, Object> a) {
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, 0, p, 0);
      EditText name = Ui.feld(this, T.k("app_anlegen.eneloop_pro_aa"), "", false);
      beschriftet(l, T.k("app_anlegen.name_akkutyps"), name);
      // Chemie / chemistry
      final List<Long> chemieIds = new ArrayList<>();
      List<String> chemieNamen = new ArrayList<>();
      for (Map.Entry<String, Object> x : Json.obj(a.get("akkutypen")).entrySet()) {
         try { chemieIds.add(Long.parseLong(x.getKey())); } catch (NumberFormatException n) { continue; }
         chemieNamen.add(String.valueOf(x.getValue()));
      }
      Spinner chemie = new Spinner(this);
      ArrayAdapter<String> ca = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, chemieNamen);
      ca.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      chemie.setAdapter(ca);
      int nimh = chemieIds.indexOf(3L);
      if (nimh >= 0) chemie.setSelection(nimh);
      beschriftet(l, T.k("begriffe.chemie"), chemie);
      EditText zellen = Ui.feld(this, "1", "1", false);
      zellen.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
      EditText cnenn = Ui.feld(this, T.k("app_anlegen.t_2_5"), "", false);
      cnenn.setInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
      cnenn.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      LinearLayout zz = Ui.spalte(this), cz = Ui.spalte(this);
      beschriftet(zz, T.k("detail.zellen"), zellen);
      beschriftet(cz, T.k("app_anlegen.kapazitaet_ah"), cnenn);
      l.addView(Ui.zeile(this, zz, cz));
      EditText herst = Ui.feld(this, T.k("app_anlegen.panasonic"), "", false);
      beschriftet(l, T.k("app_anlegen.hersteller_optional"), herst);
      EditText typbez = Ui.feld(this, T.k("app_anlegen.bk_3hcde"), "", false);
      beschriftet(l, T.k("app_anlegen.typbezeichnung_optional"), typbez);
      android.widget.AutoCompleteTextView bauform = new android.widget.AutoCompleteTextView(this);
      bauform.setSingleLine(true);
      bauform.setHint(T.k("app_anlegen.antippen_vorschlaege"));
      List<String> bf = new ArrayList<>();
      for (Object o : Json.arr(a.get("bauformen"))) bf.add(String.valueOf(o));
      bauform.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_dropdown_item_1line, bf));
      bauform.setThreshold(1);
      bauform.setOnClickListener(v -> bauform.showDropDown());
      bauform.setOnFocusChangeListener((v, f) -> { if (f) bauform.post(bauform::showDropDown); });
      beschriftet(l, T.k("app_anlegen.bauform_optional"), bauform);
      // Mac-App 0.9.3: Flachkopf (ohne Pluspol-Nippel), von der Vorlage „… Flachkopf“ vorbelegt
      // 0.9.3: flat top (no positive nub), prefilled by the "… flat top" template
      CheckBox flachkopf = new CheckBox(this);
      flachkopf.setText(T.k("flachkopf.merkmal"));
      l.addView(flachkopf);
      l.addView(Ui.klein(this, T.k("flachkopf.typ_tip")));
      final List<String> profilIds = new ArrayList<>();
      List<String> profilNamen = new ArrayList<>();
      profilIds.add("");
      profilNamen.add(T.k("app_anlegen.vorgabe_li_blei_schonend"));
      for (Map.Entry<String, Object> x : Json.obj(a.get("profile")).entrySet()) {
         profilIds.add(x.getKey());
         profilNamen.add(String.valueOf(x.getValue()));
      }
      Spinner profil = new Spinner(this);
      ArrayAdapter<String> pa = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, profilNamen);
      pa.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      profil.setAdapter(pa);
      beschriftet(l, T.k("app_anlegen.ladeprofil"), profil);
      // Mac-App 0.9.2: Ströme (für „feste Werte“ und die Vorlagen „schnell anlegen“) / currents (fixed values, templates)
      EditText ilad = Ui.feld(this, "", "", false), ientl = Ui.feld(this, "", "", false);
      for (EditText x : new EditText[]{ilad, ientl}) {
         x.setInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
         x.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      }
      LinearLayout iz = Ui.spalte(this), ez = Ui.spalte(this);
      beschriftet(iz, T.k("schnellvorlage.ilad"), ilad);
      beschriftet(ez, T.k("schnellvorlage.ientl"), ientl);
      l.addView(Ui.zeile(this, iz, ez));
      TextView svInfo = Ui.klein(this, "");
      final Map<String, Object>[] svGewaehlt = new Map[1];
      // Knopf „Schnell anlegen …“ ganz oben: Vorlage wählen füllt die Felder (alles bleibt änderbar)
      // button "quick create …" at the top: choosing a template fills the fields (everything stays editable)
      Button svKnopf = Ui.knopf(this, T.k("schnellvorlage.knopf"), v -> schnellvorlageWaehlen(a, e2 -> {
         svGewaehlt[0] = e2;
         name.setText(Json.str(e2, "name"));
         int ci = chemieIds.indexOf((long) Json.num(e2, "akkutyp", 3));
         if (ci >= 0) chemie.setSelection(ci);
         zellen.setText(String.valueOf((long) Json.num(e2, "zellen", 1)));
         cnenn.setText(zahlText(Json.num(e2, "cnenn", 0)));
         bauform.setText(Json.str(e2, "bauform"));
         ilad.setText(zahlText(Json.num(e2, "ilad", 0)));
         ientl.setText(zahlText(Json.num(e2, "ientl", 0)));
         int pi = profilIds.indexOf("fest");
         if (pi >= 0) profil.setSelection(pi);
         flachkopf.setChecked(Json.bool(e2, "flachkopf"));
         StringBuilder s = new StringBuilder(T.k("schnellvorlage.hinweis_allgemein"));
         for (Object h : Json.arr(e2.get("hinweise"))) s.append(" ").append(h);
         svInfo.setText(s.toString());
      }));
      l.addView(svKnopf, 0);
      l.addView(svInfo, 1);
      TextView fehlerText = Ui.text(this, "");
      fehlerText.setTextColor(Ui.ROT);
      l.addView(fehlerText);
      ScrollView sv = new ScrollView(this);
      sv.addView(l);
      AlertDialog dlg = new AlertDialog.Builder(this).setTitle(T.k("app_anlegen.neuer_akkutyp")).setView(sv)
            .setPositiveButton(T.k("app_anlegen.anlegen"), null)
            .setNegativeButton(T.k("knopf.abbrechen"), null).create();
      dlg.setOnShowListener(x -> {
         Button ok = dlg.getButton(AlertDialog.BUTTON_POSITIVE);
         ok.setOnClickListener(v -> {
            String n = name.getText().toString().trim();
            String c = cnenn.getText().toString().trim().replace(',', '.');
            String zl = zellen.getText().toString().trim();
            if (n.isEmpty() || c.isEmpty() || zl.isEmpty() || chemieIds.isEmpty()) {
               fehlerText.setText(T.k("app_anlegen.name_zellen_kapazitaet_angeben"));
               return;
            }
            Map<String, Object> d;
            try {
               d = Json.map("name", n, "akkutyp", chemieIds.get(chemie.getSelectedItemPosition()),
                     "zellen", Long.parseLong(zl), "cnenn", Double.parseDouble(c));
            } catch (NumberFormatException nf) {
               fehlerText.setText(T.k("app_anlegen.zellen_bzw_kapazitaet_ist"));
               return;
            }
            wennNichtLeer(d, "hersteller", herst);
            wennNichtLeer(d, "typbez", typbez);
            wennNichtLeer(d, "bauform", bauform);
            String pr = profilIds.get(Math.max(0, profil.getSelectedItemPosition()));
            if (!pr.isEmpty()) d.put("profil", pr);
            String il = ilad.getText().toString().trim().replace(',', '.');
            String ie = ientl.getText().toString().trim().replace(',', '.');
            if (!il.isEmpty()) d.put("ilad", il);
            if (!ie.isEmpty()) d.put("ientl", ie);
            d.put("flachkopf", flachkopf.isChecked());   // Mac-App 0.9.3 / 0.9.3
            if (svGewaehlt[0] != null) {                 // Mac-App 0.9.2: Vorlage „schnell anlegen“ / quick template
               Map<String, Object> e2 = svGewaehlt[0];
               d.put("schnellvorlage", Json.str(e2, "id"));
               d.put("chemie", Json.str(e2, "chemie"));
               d.put("lsd", Json.bool(e2, "lsd"));
               StringBuilder nz = new StringBuilder(T.k("schnellvorlage.notiz"));
               for (Object h : Json.arr(e2.get("hinweise"))) nz.append(" ").append(h);
               d.put("notiz", nz.length() > 400 ? nz.substring(0, 400) : nz.toString());
            }
            if (!laufend.add("typneu")) return;          // Doppeltipp-Schutz / double-tap guard
            ok.setEnabled(false);
            fehlerText.setText("");
            Api api = e.api();
            netz.execute(() -> {
               Map<String, Object> r = null;
               String f = null;
               try { r = api.akkuTypAnlegen(d); }
               catch (Exception ex) { f = ex.getMessage() == null ? ex.toString() : ex.getMessage(); }
               final Map<String, Object> rr = r;
               final String ff = f;
               ui.post(() -> {
                  laufend.remove("typneu");
                  ok.setEnabled(true);
                  if (isFinishing()) return;
                  if (ff != null) {
                     fehlerText.setText(ff);
                     return;
                  }
                  dlg.dismiss();
                  Map<String, Object> t = Json.obj(rr.get("typ"));
                  Toast.makeText(this, Json.str(rr, "meldung") + ": " + Json.str(t, "name"), Toast.LENGTH_LONG).show();
                  if (anlegenOffen) akkuAnlegenZeigen(Json.str(t, "id"));
               });
            });
         });
      });
      dlg.show();
   }

   /** Zahl ohne überflüssige Nullen (Punkt, wie die Eingabefelder). / number without needless zeros (point). */
   static String zahlText(double x) {
      String s = String.format(java.util.Locale.ROOT, "%.3f", x);
      s = s.replaceAll("0+$", "");
      return s.endsWith(".") ? s.substring(0, s.length() - 1) : s;
   }

   interface SvWahl { void gewaehlt(Map<String, Object> e); }

   /** Mac-App 0.9.2: Vorlage „schnell anlegen“ wählen – Suche und Gruppe filtern, gesperrte nur mit Grund.
    *  Die Liste kommt in der Sprache des Aufrufers vom Rechner (akkus/auswahl → schnellvorlagen).
    *  0.9.2: choose a quick template – search and group filter, locked ones only show their reason. */
   void schnellvorlageWaehlen(Map<String, Object> a, SvWahl fertig) {
      Map<String, Object> sv = Json.obj(a.get("schnellvorlagen"));
      final List<Object> alle = Json.arr(sv.get("vorlagen"));
      if (alle.isEmpty()) {
         Toast.makeText(this, T.k("schnellvorlage.treffer", "anzahl", 0), Toast.LENGTH_LONG).show();
         return;
      }
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, 0, p, 0);
      EditText suche = Ui.feld(this, T.k("schnellvorlage.suchen"), "", false);
      l.addView(suche);
      final List<String> gruppenIds = new ArrayList<>();
      List<String> gruppenNamen = new ArrayList<>();
      gruppenIds.add("");
      gruppenNamen.add(T.k("schnellvorlage.alle_gruppen"));
      for (Object o : Json.arr(sv.get("gruppen"))) {
         gruppenIds.add(Json.str(Json.obj(o), "id"));
         gruppenNamen.add(Json.str(Json.obj(o), "text"));
      }
      Spinner gruppe = new Spinner(this);
      ArrayAdapter<String> ga = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, gruppenNamen);
      ga.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
      gruppe.setAdapter(ga);
      l.addView(gruppe);
      TextView info = Ui.klein(this, T.k("schnellvorlage.hinweis_allgemein"));
      l.addView(info);
      android.widget.ListView lv = new android.widget.ListView(this);
      final List<Map<String, Object>> sichtbar = new ArrayList<>();
      final List<String> namen = new ArrayList<>();
      ArrayAdapter<String> la = new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, namen);
      lv.setAdapter(la);
      l.addView(lv, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(this, 320)));
      Runnable filtern = () -> {
         String[] w = suche.getText().toString().toLowerCase(java.util.Locale.ROOT).replace(',', '.').trim().split("\\s+");
         String g = gruppenIds.get(Math.max(0, gruppe.getSelectedItemPosition()));
         sichtbar.clear();
         namen.clear();
         for (Object o : alle) {
            Map<String, Object> e2 = Json.obj(o);
            if (!g.isEmpty() && !g.equals(Json.str(e2, "gruppe"))) continue;
            String s = Json.str(e2, "suchtext").replace(',', '.');
            boolean passt = true;
            for (String x : w) if (!x.isEmpty() && !s.contains(x)) { passt = false; break; }
            if (!passt) continue;
            sichtbar.add(e2);
            namen.add(Json.str(e2, "name") + (Json.bool(e2, "gesperrt") ? " – " + T.k("schnellvorlage.gesperrt") : ""));
         }
         la.notifyDataSetChanged();
         info.setText(T.k("schnellvorlage.treffer", "anzahl", sichtbar.size()) + " · "
               + T.k("schnellvorlage.hinweis_allgemein"));
      };
      suche.addTextChangedListener(new android.text.TextWatcher() {
         public void beforeTextChanged(CharSequence s, int st, int c, int n) { }
         public void onTextChanged(CharSequence s, int st, int b, int c) { filtern.run(); }
         public void afterTextChanged(android.text.Editable s) { }
      });
      gruppe.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
         public void onItemSelected(android.widget.AdapterView<?> av, View v, int pos, long id) { filtern.run(); }
         public void onNothingSelected(android.widget.AdapterView<?> av) { }
      });
      filtern.run();
      AlertDialog dlg = new AlertDialog.Builder(this).setTitle(T.k("schnellvorlage.titel")).setView(l)
            .setNegativeButton(T.k("knopf.abbrechen"), null).create();
      lv.setOnItemClickListener((av, v, pos, id) -> {
         Map<String, Object> e2 = sichtbar.get(pos);
         if (Json.bool(e2, "gesperrt")) {
            StringBuilder s = new StringBuilder(Json.str(e2, "sperrgrund"));
            for (Object h : Json.arr(e2.get("hinweise"))) s.append(" ").append(h);
            info.setText(s.toString());                  // gesperrt: nur Grund zeigen / locked: show the reason only
            return;
         }
         dlg.dismiss();
         fertig.gewaehlt(e2);
      });
      dlg.show();
   }

   // ------------------------------------------------------------------ 0.86: Koppeln per Code / pairing by code
   void koppeln(String text) {
      Kopplung k = Kopplung.zerlegen(text);
      if (k == null) {
         reiterZeigen("einstellungen");
         status(T.k("app_konto.ist_kein_verbindungscode_akku", "text", text), true);
         return;
      }
      status(T.k("app_konto.verbinde_per_code"), false);
      hintergrund(() -> {
         Kopplung.Ergebnis r = k.einloesen("Android " + Build.MODEL, 2500);
         boolean benutzer = "benutzer".equals(r.modus);
         Api api = new Api(r.basis, r.schluessel);
         api.pin(r.pin);                               // 0.9.3: https mit Pin / https with pin
         api.sprache(T.sprache());
         Map<String, Object> info = api.info();
         e.verbindung(r.adresse, r.basis, benutzer ? "benutzer" : "token", r.benutzer, r.schluessel);
         e.pin(r.pin);
         if (benutzer) spracheAbgleichen(api);         // 0.90: Sprache mit dem Konto abgleichen / sync language
         if (benutzer) Meldungen.geraetMelden(getApplicationContext());
         return Json.str(info, "app") + " " + Json.str(info, "version") + (benutzer ? " – " + r.benutzer : "")
               + " (" + r.adresse + ")";
      }, txt -> {
         Abholung.einrichten(this);
         netz.execute(() -> Meldungen.abholen(getApplicationContext()));
         Meldungen.kanaeleAnlegen(this);
         texteNachladen();
         reiterZeigen("uebersicht");
         status(T.k("app_konto.verbunden_per_code", "text", txt), false);
      });
   }

   // ------------------------------------------------------------------ Scan
   void scannen(int ziel) {
      scanZiel = ziel;
      if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
         requestPermissions(new String[]{Manifest.permission.CAMERA}, RECHT_KAMERA);
         return;
      }
      startActivityForResult(new Intent(this, ScanActivity.class), ziel);
   }

   // Antwort auf die Kamera-Rechtefrage: bei Ja den Scan starten, sonst Hinweis.
   // answer to the camera permission request: start the scan if granted, otherwise show a hint.
   @Override
   public void onRequestPermissionsResult(int code, String[] rechte, int[] erg) {
      super.onRequestPermissionsResult(code, rechte, erg);
      boolean ok = erg.length > 0 && erg[0] == PackageManager.PERMISSION_GRANTED;
      if (code == RECHT_KAMERA) {
         if (ok) startActivityForResult(new Intent(this, ScanActivity.class), scanZiel);
         else Toast.makeText(this, T.k("app_akkus.ohne_kamerarecht_kein_scan"), Toast.LENGTH_LONG).show();
      }
   }

   // Ergebnis eines Scans: je nach Zweck koppeln, Akku suchen oder „wo steckt“ zeigen.
   // result of a scan: depending on the purpose pair, find the battery or show "where is".
   @Override
   protected void onActivityResult(int code, int ergebnis, Intent daten) {
      super.onActivityResult(code, ergebnis, daten);
      if (ergebnis != RESULT_OK || daten == null) return;
      String text = daten.getStringExtra("text");
      if (text == null) return;
      if (code == SCAN_KOPPLUNG) {
         koppeln(text);
      } else if (code == SCAN_EINFACH) {                        // Mac-App 0.9.3
         if (einfachSeite != null) einfachSeite.gescannt(text);
         else { einfachAkku = text; reiterZeigen("einfach"); }
      } else if (code == SCAN_AKKU) {
         reiterZeigen("akkus");
         akkuSuchen(text);
      } else if (code == SCAN_WO) {
         // 0.90: Etikett → Nummer, dann „wo steckt“ / label → number, then "where is"
         Api api = e.api();
         hintergrund(() -> api.scan(text), r -> {
            if (!"akkus".equals(reiter)) reiterZeigen("akkus");
            woZeigen("akku".equals(Json.str(r, "art")) ? Json.str(r, "nummer") : text);
         });
      } else if (code == SCAN_LOTSE) {
         Api api = e.api();
         hintergrund(() -> api.scan(text), r -> {
            if ("akku".equals(Json.str(r, "art"))) {
               lotseAkku = Json.str(r, "nummer");
               vorschlag = null;
               reiterZeigen("lotse");
            } else {
               status(T.k("app_akkus.kein_akku_erkannt", "text", text), true);
            }
         });
      }
   }

   // ------------------------------------------------------------------ Ladelotse / charging pilot
   void lotseMit(String nr, String zweck) {
      lotseAkku = nr;
      lotseZweck = zweck;
      vorschlag = null;
      reiterZeigen("lotse");
      vorschlagHolen();
   }

   private LinearLayout lotseBereich;
   private EditText lotseFeld;

   void lotse() {
      inhalt.addView(Ui.titel(this, T.k("begriffe.ladelotse")));
      lotseFeld = Ui.feld(this, T.k("app_lotse.akkunummer"), lotseAkku, false);
      inhalt.addView(Ui.zeile(this, lotseFeld, Ui.knopf(this, T.k("knopf.scannen"), v -> scannen(SCAN_LOTSE))));
      inhalt.addView(Ui.zeile(this,
            Ui.grosserKnopf(this, T.k("app_lotse.voll_machen"), Ui.GRUEN, v -> {
               lotseAkku = lotseFeld.getText().toString().trim(); lotseZweck = "voll"; vorschlagHolen(); }),
            Ui.grosserKnopf(this, T.k("app_lotse.leer_voll"), Ui.BLAU, v -> {
               lotseAkku = lotseFeld.getText().toString().trim(); lotseZweck = "leer_voll"; vorschlagHolen(); })));
      // 0.87: Auswahl zeigt nur den Namen („Voll machen“ statt „voll – Voll ma..“) und hat eine eigene Zeile in
      // voller Breite; der Schlüssel steht in einer eigenen Liste.
      // 0.87: the choice shows only the name and has its own full-width row; the key is kept in a separate list.
      Spinner zweck = new Spinner(this);
      final List<String> zweckSchluessel = new ArrayList<>();
      inhalt.addView(Ui.klein(this, T.k("app_lotse.anderer_zweck")));
      inhalt.addView(zweck, new LinearLayout.LayoutParams(-1, -2));
      inhalt.addView(Ui.knopf(this, T.k("app_lotse.vorschlag_diesen_zweck"), v -> {
         lotseAkku = lotseFeld.getText().toString().trim();
         int pos = zweck.getSelectedItemPosition();
         if (pos >= 0 && pos < zweckSchluessel.size()) lotseZweck = zweckSchluessel.get(pos);
         vorschlagHolen();
      }), new LinearLayout.LayoutParams(-1, -2));
      lotseBereich = Ui.spalte(this);
      inhalt.addView(lotseBereich);
      lotsePlaeneBereich = Ui.spalte(this);
      inhalt.addView(Ui.titel(this, T.k("app_lotse.laufende_wartende_plaene")));
      inhalt.addView(lotsePlaeneBereich);
      lotseStand = Ui.klein(this, "");
      inhalt.addView(lotseStand);
      Api api = e.api();
      hintergrund(api::status, st -> steuernErlaubt = Json.bool(st, "steuern"));
      hintergrund(api::lotseEinstellungen, st -> {
         if (!Json.bool(st, "an")) {
            lotseBereich.addView(Ui.text(this, T.k("app_lotse.ladelotse_ist_akku_werkzeug")));
         }
         List<String> z = new ArrayList<>();
         zweckSchluessel.clear();
         for (Map.Entry<String, Object> x : Json.obj(st.get("zwecke")).entrySet()) {
            zweckSchluessel.add(x.getKey());
            z.add(String.valueOf(x.getValue()));
         }
         ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, z);
         ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
         zweck.setAdapter(ad);
         int i = zweckSchluessel.indexOf(lotseZweck);
         if (i >= 0) zweck.setSelection(i);
         if (vorschlag != null) vorschlagZeigen();
      });
      plaeneLaden();
   }

   private LinearLayout lotsePlaeneBereich;
   private TextView lotseStand;
   private boolean steuernErlaubt;
   private String lotsePruefTextWert = "";
   private int lotsePruefFarbe = Color.GRAY;

   /** Ersatz, falls ein älterer Dienst (vor 0.8.7) noch keinen status_text liefert. 0.87: als Wartebedingung
    *  formuliert („wartet, bis … frei ist“), nicht als Zustand.
    *  fallback for older services without status_text; 0.87: worded as the waiting condition. */
   static String planZustand(String z, String kt) {
      switch (z) {
         case "laeuft": return T.k("app_lotse.laeuft", "kanal", kt);
         case "wartet": return T.k("app_lotse.wartet_bis_frei_ist", "kanal", kt);
         case "wartet_verbindung": return T.k("app_lotse.wartet_einschalten_verbinden_geraets");
         case "naechster": return T.k("app_lotse.naechster_schritt_vorschlag_holen");
         case "frei_gemeldet": return T.k("app_lotse.ist_frei_gemeldet_akku", "kanal", kt);
         default: return z;
      }
   }

   /** Mac-App 0.9.2: Text „Am Ladegerät …“ aus dem Katalog (Schlüssel + Werte vom Dienst), sonst der fertige Text
    *  des Dienstes; null, wenn am Gerät nichts zu tun ist.
    *  Mac app 0.9.2: "At the charger …" text from the catalogue (key + values from the service), else the
    *  service's ready text; null if nothing has to be done at the device. */
   static String amGeraetText(Map<String, Object> pl) {
      if (!Json.bool(pl, "am_geraet")) return null;
      String sch = Json.str(pl, "am_geraet_schluessel");
      Map<String, Object> w = Json.obj(pl.get("am_geraet_werte"));
      String t = sch.isEmpty() ? sch : T.k(sch, "geraet", Json.str(w, "geraet"), "akku", Json.str(w, "akku"),
            "kanal", Json.str(w, "kanal"), "ziel_geraet", Json.str(w, "ziel_geraet"), "ziel", Json.str(w, "ziel"));
      if (t.isEmpty() || t.equals(sch)) t = Json.str(pl, "am_geraet_text");
      return t.isEmpty() ? null : t;
   }

   /** Mac-App 0.9.2: fette, farbige Zeile mit Hand-Symbol für einen Schritt am Ladegerät (oder null).
    *  Mac app 0.9.2: bold coloured line with a hand symbol for a step at the charger (or null). */
   View amGeraetZeile(Map<String, Object> pl) {
      String t = amGeraetText(pl);
      if (t == null) return null;
      TextView z = Ui.text(this, "\u270b " + t);
      z.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      z.setTextColor(Ui.GELB);
      z.setContentDescription(t + " – " + T.k("lotse_geraet.hinweis"));
      return z;
   }

   /** Pläne laden (auch vom Takt): Akku, Zweck, Kanal, Zustand, „Abbrechen …“.
    *  load plans (also from the timer) with an "Abort …" button. 0.86: Felder heißen nummer/gid (vorher leer). */
   void plaeneLaden() {
      if (lotsePlaeneBereich == null) return;
      final LinearLayout b = lotsePlaeneBereich;
      Api api = e.api();
      hintergrund(api::lotsePlaene, r -> {
         if (!"lotse".equals(reiter)) return;
         b.removeAllViews();
         List<Object> l = Json.arr(r.get("plaene"));
         if (l.isEmpty()) b.addView(Ui.klein(this, T.k("app_lotse.keine")));
         for (Object o : l) {
            Map<String, Object> pl = Json.obj(o);
            String nr = Json.str(pl, "nummer"), zu = Json.str(pl, "zustand");
            LinearLayout k = Ui.karte(this, "laeuft".equals(zu) ? Ui.GRUEN : Ui.GRAU);
            // 0.87: Gerätename · Kanal statt „g1 K1“, Zustand als Satz vom Dienst (status_text)
            // 0.87: device name · channel instead of "g1 K1", state as a sentence from the service
            String zn = Json.str(pl, "zweck_name");
            String kt = Json.str(pl, "kanal_text");
            if (kt.isEmpty()) kt = Json.str(pl, "gid") + " K" + Json.str(pl, "kanal");
            String st = Json.str(pl, "status_text");
            if (st.isEmpty()) st = planZustand(zu, kt);
            TextView kopf = Ui.text(this, T.k("detail.titel", "nummer", nr) + " · " + (zn.isEmpty() ? Json.str(pl, "zweck") : zn));
            kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            k.addView(kopf);
            k.addView(Ui.text(this, st));
            View ag = amGeraetZeile(pl);
            if (ag != null) k.addView(ag);
            k.addView(Ui.knopf(this, T.k("knopf.abbrechen") + " …", v -> planAbbrechen(nr, zu)));
            b.addView(k);
         }
      });
   }

   /** 0.86: begonnenen Vorgang abbrechen – nur mit Rückfrage; ohne „steuern“ klarer Hinweis.
    *  abort a started process – only after confirmation; without control a clear hint. */
   void planAbbrechen(String nr, String zustand) {
      AlertDialog.Builder d = new AlertDialog.Builder(this).setTitle(T.k("app_lotse.vorgang_abbrechen_akku", "nummer", nr));
      if ("laeuft".equals(zustand)) {
         if (steuernErlaubt) {
            d.setMessage(T.k("app_lotse.kanal_stoppen_plan_beenden"))
             .setPositiveButton(T.k("app_lotse.kanal_stoppen"), (x, w) -> abbrechenSenden(nr, true))
             .setNeutralButton(T.k("app_lotse.nur_plan_beenden"), (x, w) -> abbrechenSenden(nr, false));
         } else {
            d.setMessage(T.k("app_lotse.steuern_ueber_schnittstelle_ist"))
             .setPositiveButton(T.k("app_lotse.nur_plan_beenden"), (x, w) -> abbrechenSenden(nr, false));
         }
      } else {
         d.setMessage(T.k("app_lotse.diesen_plan_beenden"))
          .setPositiveButton(T.k("app_lotse.plan_beenden"), (x, w) -> abbrechenSenden(nr, false));
      }
      d.setNegativeButton(T.k("knopf.zurueck"), null).show();
   }

   void abbrechenSenden(String nr, boolean stoppen) {
      if (!laufend.add("abbrechen:" + nr)) return;
      Api api = e.api();
      final int gen = generation;
      netz.execute(() -> {
         String text;
         boolean ok;
         try {
            text = Json.str(api.lotseAbbrechen(nr, stoppen), "meldung");
            ok = true;
         } catch (Exception x) {
            text = x.getMessage();
            ok = false;
         }
         final String t = text;
         final boolean gut = ok;
         ui.post(() -> {
            laufend.remove("abbrechen:" + nr);
            if (isFinishing()) return;
            // Fehler nie stumm: Dialog mit dem Text des Dienstes / errors never silent: dialog with the text
            new AlertDialog.Builder(this).setTitle(gut ? T.k("app_lotse.abgebrochen") : T.k("app_lotse.nicht_moeglich"))
                  .setMessage(t == null ? "" : t).setPositiveButton("OK", null).show();
            if (gen == generation) { plaeneLaden(); lotseAuffrischen(); }
         });
      });
   }

   /** Takt im Ladelotsen: Pläne und – wenn ein Vorschlag offen ist – den Vorschlag neu holen; die Wahl des
    *  Benutzers (überstimmter Kanal) bleibt, solange der Kanal noch angeboten wird.
    *  pilot timer: reload plans and the open proposal; the user's chosen channel stays while still offered. */
   void lotseAuffrischen() {
      plaeneLaden();
      if (vorschlag == null || lotseAkku.isEmpty()) return;
      Api api = e.api();
      final String akku = Json.str(vorschlag, "akku"), zweck = Json.str(vorschlag, "zweck");
      final String gid = gewaehlt == null ? "" : Json.str(gewaehlt, "gid");
      final double kanal = gewaehlt == null ? -1 : Json.num(gewaehlt, "kanal", -1);
      final boolean ueberstimmt = gewaehltVomBenutzer;
      hintergrund(() -> api.lotseVorschlag(akku, zweck), r -> {
         if (!"lotse".equals(reiter) || vorschlag == null || !akku.equals(Json.str(vorschlag, "akku"))) return;
         Map<String, Object> neuGew = r.get("vorschlag") == null ? null : Json.obj(r.get("vorschlag"));
         if (ueberstimmt && !gid.isEmpty()) {
            for (Object o : Json.arr(r.get("alternativen"))) {
               Map<String, Object> a = Json.obj(o);
               if (gid.equals(Json.str(a, "gid")) && kanal == Json.num(a, "kanal", -2)) neuGew = a;
            }
         }
         boolean gleich = neuGew != null && gid.equals(Json.str(neuGew, "gid")) && kanal == Json.num(neuGew, "kanal", -2);
         if (!gleich) { lotsePruefTextWert = ""; gewaehltVomBenutzer = false; }
         vorschlag = r;
         gewaehlt = neuGew;
         vorschlagZeigen();
         if (lotseStand != null) lotseStand.setText(T.k("allgemein.stand", "zeit", uhrzeit()) + " · " + T.k("app_lotse.frischt_alle_3_s"));
         status("", false);
      });
   }

   private boolean gewaehltVomBenutzer;

   static String uhrzeit() {
      return new java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.GERMANY).format(new java.util.Date());
   }

   void vorschlagHolen() {
      if (lotseAkku.isEmpty()) {
         status(T.k("app_lotse.akkunummer_eingeben_scannen"), true);
         return;
      }
      Api api = e.api();
      final String akku = lotseAkku, zweck = lotseZweck;
      status(T.k("app_lotse.vorschlag_wird_geholt"), false);
      hintergrund(() -> api.lotseVorschlag(akku, zweck), r -> {
         status("", false);
         vorschlag = r;
         gewaehlt = Json.obj(r.get("vorschlag"));
         if (r.get("vorschlag") == null) gewaehlt = null;
         gewaehltVomBenutzer = false;
         lotsePruefTextWert = "";
         vorschlagZeigen();
      });
   }

   void vorschlagZeigen() {
      if (lotseBereich == null || vorschlag == null) return;
      lotseBereich.removeAllViews();
      Map<String, Object> r = vorschlag;
      lotseBereich.addView(Ui.titel(this, Json.str(r, "zweck_name") + " – " + T.k("detail.titel", "nummer", Json.str(r, "akku"))));
      if (!Json.str(r, "hinweis").isEmpty()) {
         TextView h = Ui.text(this, Json.str(r, "hinweis"));
         h.setTextColor(Ui.GELB);
         lotseBereich.addView(h);
      }
      // 0.86: bestes Gerät ausgeschaltet → Aufforderung „einschalten und verbinden“, warten bis verbunden
      // 0.86: best device switched off → request "switch on and connect", wait until connected
      if (r.get("nicht_verbunden_besser") != null) {
         Map<String, Object> nv = Json.obj(r.get("nicht_verbunden_besser"));
         LinearLayout k = Ui.karte(this, Ui.GELB);
         k.addView(Ui.text(this, T.k("app_lotse.besten_waere_etwa_aber", "kanal", titel(nv),
               "programm", Json.str(nv, "programm_name"), "dauer", T.dauer(Json.num(nv, "dauer_s", 0)))));
         String auff = Json.str(r, "aufforderung");
         if (auff.isEmpty()) auff = Json.str(nv, T.deutsch() ? "aufforderung" : "aufforderung_en");
         TextView at = Ui.text(this, auff);
         at.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
         k.addView(at);
         k.addView(Ui.knopf(this, T.k("app_lotse.warten_meldung_wenn_verbunden"), v ->
               wartenSenden((Button) v, Json.str(r, "akku"), Json.str(r, "zweck"), Json.str(nv, "gid"),
                     (int) Json.num(nv, "kanal", 1), true, T.k("app_lotse.plan_angelegt_meldung_sobald"))));
         if (gewaehlt != null) k.addView(Ui.klein(this, T.k("app_lotse.darunter_naechstbeste_verbundene_kan")));
         lotseBereich.addView(k);
      }
      if (gewaehlt == null) {
         lotseBereich.addView(Ui.text(this, T.k("app_lotse.kein_passender_freier_kanal")));
         for (Object o : Json.arr(r.get("ungeeignet"))) {
            Map<String, Object> u = Json.obj(o);
            lotseBereich.addView(Ui.klein(this, titel(u) + ": " + Json.str(u, "grund")));
         }
         return;
      }
      lotseBereich.addView(kanalVorschlagKarte(gewaehlt, true));
      // 0.9.3: Flachkopf-Akku → Kontakt-Hinweis schon beim Einlegen (Text vom Dienst, in der Sprache der Anfrage)
      // 0.9.3: flat-top battery → contact hint already when inserting (text from the service, request language)
      if (!Json.str(r, "flachkopf_hinweis").isEmpty()) {
         TextView fk = Ui.text(this, Json.str(r, "flachkopf_hinweis"));
         fk.setTextColor(Ui.GELB);
         lotseBereich.addView(fk);
      }
      Map<String, Object> besser = Json.obj(r.get("belegt_besser"));
      if (r.get("belegt_besser") != null) {
         lotseBereich.addView(Ui.text(this, T.k("app_lotse.besser_waere_belegt_frei",
               "kanal", titel(besser), "dauer", T.dauer(Json.num(besser, "restzeit_s", 0)))));
         lotseBereich.addView(Ui.knopf(this, T.k("app_lotse.diesen_kanal_warten"), v ->
               wartenSenden((Button) v, Json.str(r, "akku"), Json.str(r, "zweck"), Json.str(besser, "gid"),
                     (int) Json.num(besser, "kanal", 1), false, T.k("app_lotse.plan_angelegt_meldung_wenn"))));
      }
      List<Object> alt = Json.arr(r.get("alternativen"));
      if (!alt.isEmpty()) {
         lotseBereich.addView(Ui.klein(this, T.k("app_lotse.anderen_kanal_waehlen_ueberstimmen")));
         RadioGroup rg = new RadioGroup(this);
         List<Map<String, Object>> alle = new ArrayList<>();
         alle.add(Json.obj(r.get("vorschlag")));
         for (Object o : alt) alle.add(Json.obj(o));
         for (int i = 0; i < alle.size(); i++) {
            Map<String, Object> a = alle.get(i);
            RadioButton rb = new RadioButton(this);
            rb.setId(1000 + i);
            String gr = Json.arr(a.get("gruende_schlechter")).isEmpty() ? (i == 0 ? T.k("app_lotse.vorschlag") : "")
                  : String.valueOf(Json.arr(a.get("gruende_schlechter")).get(0));
            rb.setText(titel(a) + (gr.isEmpty() ? "" : " – " + gr) + (Json.bool(a, "belegt") ? T.k("app_lotse.belegt") : ""));
            rb.setChecked(Json.str(a, "titel").equals(Json.str(gewaehlt, "titel")));
            rg.addView(rb);
         }
         rg.setOnCheckedChangeListener((g, id) -> {
            gewaehlt = alle.get(id - 1000);
            gewaehltVomBenutzer = true;
            lotsePruefTextWert = "";
            vorschlagZeigen();
         });
         lotseBereich.addView(rg);
      }
      // 0.86: Dienst programmiert nicht → vor „Leg los“ zeigen, was am Gerät einzustellen ist
      // 0.86: the service does not program → show before "go" what to set on the device
      String einst = einstellenHinweis();
      if (!einst.isEmpty()) {
         TextView eh = Ui.text(this, einst);
         eh.setTextColor(Ui.GELB);
         eh.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
         lotseBereich.addView(eh);
      }
      TextView pruefText = Ui.text(this, lotsePruefTextWert);
      pruefText.setTextColor(lotsePruefFarbe);
      Button leglos = Ui.grosserKnopf(this, T.k("app_lotse.leg_los"), Ui.GRUEN, v -> legLos(pruefText));
      lotseBereich.addView(Ui.zeile(this,
            Ui.knopf(this, T.k("app_lotse.spannung_pruefen"), v -> pruefen(pruefText)), leglos));
      lotseBereich.addView(pruefText);
   }

   /** Satz „Bitte am Gerät einstellen: …“ für den gewählten Kanal ("" = nichts einzustellen bzw. Programm stellt
    *  selbst ein). / "please set on the device: …" for the chosen channel. */
   String einstellenHinweis() {
      if (vorschlag == null || gewaehlt == null || !vorschlag.containsKey("programmiert")
            || Json.bool(vorschlag, "programmiert")) return "";
      List<Object> l = Json.arr(gewaehlt.get("einstellen"));
      if (l.isEmpty()) return "";
      if (gewaehlt.equals(Json.obj(vorschlag.get("vorschlag"))) && !Json.str(vorschlag, "einstellen_hinweis").isEmpty())
         return Json.str(vorschlag, "einstellen_hinweis");
      List<String> t = new ArrayList<>();
      for (Object o : l) t.add(Json.str(Json.obj(o), T.deutsch() ? "text" : "text_en"));
      return T.k("app_lotse.geraet_bzw_programm_einstellen")
            + String.join(", ", t) + ".";
   }

   View kanalVorschlagKarte(Map<String, Object> v, boolean hervor) {
      LinearLayout k = Ui.karte(this, hervor ? Ui.GRUEN : Ui.GRAU);
      TextView kopf = Ui.text(this, titel(v));
      kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
      kopf.setTextSize(17);
      k.addView(kopf);
      k.addView(Ui.text(this, Json.str(v, "programm_name") + " · " + T.k("app_lotse.strom_laden") + " " + T.zahl(Json.num(v, "ilad", 0), 2)
            + " A" + (Json.num(v, "ientl", 0) > 0 ? " · " + T.k("app_lotse.strom_entladen") + " " + T.zahl(Json.num(v, "ientl", 0), 2) + " A" : "")
            + " · " + T.k("app_lotse.etwa", "dauer", T.dauer(Json.num(v, "dauer_s", 0)))));
      List<String> merkmale = new ArrayList<>();
      if (Json.bool(v, "fuehler")) merkmale.add(T.k("app_lotse.temperaturfuehler"));
      if (Json.bool(v, "je_zelle")) merkmale.add(T.k("app_lotse.misst_je_zelle"));
      if (Json.bool(v, "belegt")) merkmale.add(T.k("app_lotse.belegt_2"));
      if (!merkmale.isEmpty()) k.addView(Ui.klein(this, String.join(" · ", merkmale)));
      for (Object h : Json.arr(v.get("hinweise"))) k.addView(Ui.klein(this, "• " + h));
      return k;
   }

   /** 0.87: Kanaltitel („ALC 7000 Expert · Kanal 1“) in der Sprache des Handys. / channel title in the phone language. */
   static String titel(Map<String, Object> v) {
      String en = Json.str(v, "titel_en");
      return !T.deutsch() && !en.isEmpty() ? en : Json.str(v, "titel");
   }

   /** 0.87: „Warten“ senden – Knopf bis zur Antwort gesperrt (Doppeltipp), Ablehnung (409: Plan gibt es schon)
    *  als Dialog mit dem Text des Dienstes.
    *  0.87: send "wait" – button disabled until the answer (double tap), refusal (409) as a dialog. */
   void wartenSenden(Button knopf, String akku, String zweck, String gid, int kanal, boolean verbindung, String okText) {
      if (!laufend.add("warten:" + akku)) return;
      knopf.setEnabled(false);
      Api api = e.api();
      netz.execute(() -> {
         String fehlerText = null;
         try {
            api.lotseWarten(akku, zweck, gid, kanal, verbindung);
         } catch (Exception x) {
            fehlerText = x.getMessage() == null ? x.toString() : x.getMessage();
         }
         final String f = fehlerText;
         ui.post(() -> {
            laufend.remove("warten:" + akku);
            knopf.setEnabled(true);
            if (isFinishing()) return;
            if (f == null) Toast.makeText(this, okText, Toast.LENGTH_LONG).show();
            else new AlertDialog.Builder(this).setTitle(T.k("app_lotse.nicht_angelegt"))
                  .setMessage(f).setPositiveButton("OK", null).show();
            plaeneLaden();
         });
      });
   }

   void pruefen(TextView ausgabe) {
      if (gewaehlt == null) return;
      Api api = e.api();
      final String akku = Json.str(vorschlag, "akku"), zweck = Json.str(vorschlag, "zweck");
      final String gid = Json.str(gewaehlt, "gid");
      final int kanal = (int) Json.num(gewaehlt, "kanal", 1);
      ausgabe.setText(T.k("app_lotse.pruefe"));
      hintergrund(() -> api.lotsePruefen(akku, zweck, gid, kanal), r -> {
         StringBuilder b = new StringBuilder();
         b.append(Json.bool(r, "ok") ? T.k("app_lotse.ordnung") : T.k("app_lotse.achtung"));
         if (r.get("spannung") != null) b.append(T.zahl(Json.num(r, "spannung", 0), 3)).append(" V. ");
         b.append(Json.str(r, "spannung_text"));
         Object f = r.get("fehler");
         if (f instanceof List) for (Object x : (List<?>) f) b.append("\n• ").append(x);
         else if (f != null && !String.valueOf(f).isEmpty()) b.append("\n• ").append(f);
         ausgabe.setText(b.toString());
         ausgabe.setTextColor(Json.bool(r, "ok") ? Ui.GRUEN : Ui.ROT);
         lotsePruefTextWert = b.toString();
         lotsePruefFarbe = Json.bool(r, "ok") ? Ui.GRUEN : Ui.ROT;
      }, ausgabe);
   }

   /** „Leg los“ nur mit Bestätigung im Dialog (bei Li-Ion „Leer und voll“ zusätzlich Haken „verstanden“).
    *  "Go" only after confirmation (Li-ion discharge/charge additionally needs "understood"). */
   void legLos(TextView ausgabe) {
      if (gewaehlt == null || vorschlag == null) return;
      final String akku = Json.str(vorschlag, "akku"), zweck = Json.str(vorschlag, "zweck");
      final String gid = Json.str(gewaehlt, "gid");
      final int kanal = (int) Json.num(gewaehlt, "kanal", 1);
      LinearLayout l = Ui.spalte(this);
      int p = Ui.dp(this, 16);
      l.setPadding(p, p, p, 0);
      l.addView(Ui.text(this, T.k("app_lotse.akku", "zweck",
            Json.str(vorschlag, "zweck_name"), "nummer", akku, "kanal", titel(gewaehlt)) + "\n" + Json.str(gewaehlt, "programm_name")
            + ", " + T.k("app_lotse.strom_laden") + " " + T.zahl(Json.num(gewaehlt, "ilad", 0), 2) + " A"));
      l.addView(Ui.klein(this, T.k("app_lotse.akku_richtig_gepolt_eingelegt")));
      String einst = einstellenHinweis();
      if (!einst.isEmpty()) {
         TextView eh = Ui.text(this, einst);
         eh.setTextColor(Ui.GELB);
         l.addView(eh);
      }
      CheckBox verstanden = new CheckBox(this);
      boolean extra = Json.bool(vorschlag, "bestaetigen");
      if (extra) {
         verstanden.setText(T.k("app_lotse.hinweis_gelesen", "text", Json.str(vorschlag, "hinweis")));
         l.addView(verstanden);
      }
      l.addView(Ui.klein(this, T.k("app_uebersicht.meldung")));
      Spinner an = meldungAnWahl();
      l.addView(an);
      new AlertDialog.Builder(this).setTitle(T.k("app_lotse.leg_los_2")).setView(l)
            .setPositiveButton(T.k("app_lotse.leg_los_3"), (d, w) -> {
               if (extra && !verstanden.isChecked()) {
                  Toast.makeText(this, T.k("app_lotse.erst_hinweis_bestaetigen"),
                        Toast.LENGTH_LONG).show();
                  return;
               }
               Api api = e.api();
               String ziel = MELDUNG_AN[an.getSelectedItemPosition()];
               // 0.87: Doppeltipp-Schutz – solange ein Start läuft, kein zweiter / double-tap guard
               if (!laufend.add("start:" + akku)) return;
               ausgabe.setText(T.k("app_lotse.starte"));
               ui.postDelayed(() -> laufend.remove("start:" + akku), 30000);
               hintergrund(() -> { try { return api.lotseStart(akku, zweck, gid, kanal, ziel); }
                                   finally { ui.post(() -> laufend.remove("start:" + akku)); } }, r -> {
                  ausgabe.setText(Json.str(r, "meldung"));
                  ausgabe.setTextColor(Json.bool(r, "ok") ? Ui.GRUEN : Ui.ROT);
                  lotsePruefTextWert = Json.str(r, "meldung");
                  lotsePruefFarbe = Json.bool(r, "ok") ? Ui.GRUEN : Ui.ROT;
                  plaeneLaden();
               }, ausgabe);
            })
            .setNegativeButton(T.k("knopf.abbrechen"), null).show();
   }

   // ------------------------------------------------------------------ Gastakkus / guest batteries
   /** Gastakkus als Unterseite der Akkus (0.90; vorher eigener Reiter). / guest batteries as a sub-page (0.90). */
   void gaesteZeigen() {
      unterseiteBeginnen("gaeste", T.k("app_gast.gastakkus"));
      LinearLayout liste = Ui.spalte(this);
      inhalt.addView(liste);
      inhalt.addView(Ui.titel(this, T.k("app_gast.gastakku_anlegen")));
      Spinner vorlage = new Spinner(this), typ = new Spinner(this);
      EditText zellen = Ui.feld(this, T.k("detail.zellen"), "1", false);
      zellen.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
      EditText cnenn = Ui.feld(this, T.k("app_gast.nennkapazitaet_ah"), "", false);
      // Komma UND Punkt zulassen (sonst wird aus „2,1“ still „21“) / allow comma AND dot (else "2,1" silently becomes "21")
      cnenn.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      cnenn.setInputType(android.text.InputType.TYPE_CLASS_NUMBER | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
      cnenn.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789.,"));
      EditText besitzer = Ui.feld(this, T.k("detail.besitzer"), "", false);
      EditText bez = Ui.feld(this, T.k("app_gast.bezeichnung_kamera_akku"), "", false);
      EditText notiz = Ui.feld(this, T.k("detail.notiz"), "", false);
      inhalt.addView(Ui.klein(this, T.k("app_gast.vorlage_ohne_vorlage_typ")));
      inhalt.addView(vorlage);
      inhalt.addView(typ);
      inhalt.addView(Ui.zeile(this, zellen, cnenn));
      inhalt.addView(besitzer);
      inhalt.addView(bez);
      inhalt.addView(notiz);
      List<Object> vorlagenIds = new ArrayList<>();
      List<Object> typIds = new ArrayList<>();
      TextView erg = Ui.text(this, "");
      inhalt.addView(Ui.knopf(this, T.k("app_anlegen.anlegen"), v -> {
         Object vid = vorlagenIds.isEmpty() ? null : vorlagenIds.get(vorlage.getSelectedItemPosition());
         Object tid = typIds.isEmpty() ? null : typIds.get(typ.getSelectedItemPosition());
         Object zz = zellen.getText().toString().trim().isEmpty() ? null : Long.parseLong(zellen.getText().toString().trim());
         String c = cnenn.getText().toString().trim().replace(',', '.');
         Object cc = c.isEmpty() ? null : Double.parseDouble(c);
         Api api = e.api();
         hintergrund(() -> api.gastAnlegen(vid, vid == null ? tid : null, vid == null ? zz : null, vid == null ? cc : null,
               besitzer.getText().toString(), notiz.getText().toString(), bez.getText().toString()), nr -> {
            erg.setText(T.k("app_gast.angelegt_etikett_desktop_drucken", "nummer", nr));
            erg.setTextColor(Ui.GRUEN);
            gaesteListe(liste);
         });
      }));
      inhalt.addView(erg);
      Api api = e.api();
      hintergrund(api::gastTypen, t -> {
         List<String> vn = new ArrayList<>();
         vn.add(T.k("app_gast.ohne_vorlage"));
         vorlagenIds.add(null);
         for (Object o : Json.arr(t.get("vorlagen"))) {
            Map<String, Object> x = Json.obj(o);
            vn.add(Json.str(x, "name"));
            vorlagenIds.add(x.get("id"));
         }
         vorlage.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, vn));
         List<String> tn = new ArrayList<>();
         for (Map.Entry<String, Object> x : Json.obj(t.get("akkutypen")).entrySet()) {
            tn.add(String.valueOf(x.getValue()));
            typIds.add(Long.parseLong(x.getKey()));
         }
         typ.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, tn));
      });
      gaesteListe(liste);
   }

   void gaesteListe(LinearLayout liste) {
      Api api = e.api();
      hintergrund(api::gastListe, r -> {
         liste.removeAllViews();
         List<Object> l = Json.arr(r.get("gaeste"));
         if (l.isEmpty()) liste.addView(Ui.klein(this, T.k("app_gast.keine_gastakkus")));
         List<String> nachfrage = new ArrayList<>();
         for (Object o : Json.arr(r.get("nachfrage"))) nachfrage.add(Json.str(Json.obj(o), "nummer"));
         for (Object o : l) {
            Map<String, Object> g = Json.obj(o);
            String nr = Json.str(g, "nummer");
            LinearLayout k = Ui.karte(this, nachfrage.contains(nr) ? Ui.GELB : Ui.GRAU);
            TextView kopf = Ui.text(this, nr + "  " + Json.str(g, "vname"));
            kopf.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            k.addView(kopf);
            k.addView(Ui.klein(this, T.k("detail.besitzer") + ": " + Json.str(g, "besitzer") + " · " + T.k("detail.seit", "datum", Json.str(g, "gast_seit"))
                  + (Json.str(g, "zuletzt").isEmpty() ? "" : " · " + T.k("app_gast.zuletzt", "datum", Json.str(g, "zuletzt")))));
            if (!Json.str(g, "notiz").isEmpty()) k.addView(Ui.klein(this, Json.str(g, "notiz")));
            if (nachfrage.contains(nr)) k.addView(Ui.klein(this, T.k("app_gast.lange_nicht_benutzt_bleibt")));
            k.setOnClickListener(v -> akkuOeffnen(nr));
            liste.addView(k);
         }
      });
   }

   // ------------------------------------------------------------------ Meldungen / notifications
   void meldungen() {
      inhalt.addView(Ui.titel(this, T.k("nav.meldungen")));
      inhalt.addView(Ui.knopf(this, T.k("app_meldungen.jetzt_abholen"), v -> {
         benachrichtigungsRecht();
         netz.execute(() -> {
            int n = Meldungen.abholen(getApplicationContext());
            ui.post(() -> {
               Toast.makeText(this, n < 0 ? T.k("app_meldungen.abholen_fehlgeschlagen")
                     : T.k("app_meldungen.neue_meldung_en", "anzahl", n), Toast.LENGTH_SHORT).show();
               if ("meldungen".equals(reiter)) reiterZeigen("meldungen");
            });
         });
      }));
      List<Object> l;
      try {
         l = Json.arr(Json.lesen(e.letzteMeldungen()));
      } catch (RuntimeException x) {
         l = new ArrayList<>();
      }
      if (l.isEmpty()) inhalt.addView(Ui.klein(this, T.k("app_meldungen.noch_keine_meldungen_abgeholt")));
      for (Object o : l) {
         Map<String, Object> m = Json.obj(o);
         String art = Json.str(m, "art");
         LinearLayout k = Ui.karte(this, "fehler".equals(art) ? Ui.ROT : "fertig".equals(art) ? Ui.GRUEN
               : "warnung".equals(art) ? Ui.GELB : Ui.GRAU);
         k.addView(Ui.text(this, Json.str(m, "text")));
         k.addView(Ui.klein(this, Json.str(m, "zeit").replace('T', ' ') + " · " + Einstellungen.artName(art)
               + (e.art(art) ? "" : T.k("app_meldungen.diesem_handy_abgewaehlt"))));
         inhalt.addView(k);
      }

      inhalt.addView(Ui.titel(this, T.k("app_meldungen.diesem_handy_zeigen")));
      for (String art : Einstellungen.ARTEN) {
         CheckBox cb = new CheckBox(this);
         cb.setText(Einstellungen.artName(art));
         cb.setChecked(e.art(art));
         cb.setOnCheckedChangeListener((b, an) -> {
            e.art(art, an);
            if (an) benachrichtigungsRecht();
            geraetMeldenSpaeter();
         });
         inhalt.addView(cb);
      }
      inhalt.addView(Ui.klein(this, T.k("app_meldungen.welche_meldungen_dein_benutzer")));
      EditText ruhe = Ui.feld(this, T.k("app_meldungen.ruhezeit_ohne_ton_22"), e.ruhe(), false);
      inhalt.addView(Ui.zeile(this, ruhe, Ui.knopf(this, T.k("knopf.uebernehmen"), v -> {
         String r = ruhe.getText().toString().trim();
         if (!r.isEmpty() && !r.matches("\\d{1,2}:\\d{2}\\s*-\\s*\\d{1,2}:\\d{2}")) {
            Toast.makeText(this, T.k("app_meldungen.als_22_00_07"), Toast.LENGTH_LONG).show();
            return;
         }
         e.ruhe(r.replace(" ", ""));
         geraetMeldenSpaeter();
      })));

      inhalt.addView(Ui.titel(this, T.k("app_meldungen.abholung_hintergrund")));
      RadioGroup rg = new RadioGroup(this);
      String[][] arten = {
         {Einstellungen.AUS, T.k("app_meldungen.aus_nur_wenn_app")},
         {Einstellungen.SPARSAM, T.k("app_meldungen.sparsam_etwa_alle_15")},
         {Einstellungen.SCHNELL, T.k("app_meldungen.schnell_jede_minute_daueranzeige")}};
      for (int i = 0; i < arten.length; i++) {
         RadioButton rb = new RadioButton(this);
         rb.setId(2000 + i);
         rb.setText(arten[i][1]);
         rb.setChecked(arten[i][0].equals(e.hintergrund()));
         rg.addView(rb);
      }
      rg.setOnCheckedChangeListener((g, id) -> {
         e.hintergrund(arten[id - 2000][0]);
         if (!Einstellungen.AUS.equals(arten[id - 2000][0])) benachrichtigungsRecht();
         Abholung.einrichten(this);
      });
      inhalt.addView(rg);
      inhalt.addView(Ui.klein(this, T.k("app_meldungen.es_gibt_keinen_push")));
      inhalt.addView(Ui.knopf(this, T.k("app_meldungen.android_einstellungen_benachrichtigu"), v ->
            startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()))));
   }

   void benachrichtigungsRecht() {
      if (Build.VERSION.SDK_INT >= 33
            && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
         requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, RECHT_MELDUNG);
      }
   }

   void geraetMeldenSpaeter() {
      netz.execute(() -> {
         try {
            Meldungen.geraetMelden(getApplicationContext());
         } catch (Exception x) {
            ui.post(() -> fehler(x));
         }
      });
   }

   // ------------------------------------------------------------------ Einstellungen/Konto / settings/account
   /** 0.9.1: Sprachliste aus dem Katalog ("" = wie Handy). / language list from the catalogue. */
   static String[] sprachenListe() {
      java.util.List<String> l = new java.util.ArrayList<>();
      l.add("");
      l.addAll(T.sprachen());
      return l.toArray(new String[0]);
   }

   /** 0.90: Reiter Einstellungen/Konto: Sprache, Konto/Verbindung, Hilfe, Über.
    *  0.90: settings/account tab: language, account/connection, help, about. */
   void einstellungen() {
      inhalt.addView(Ui.titel(this, T.k("konto.sprache")));
      RadioGroup sg = new RadioGroup(this);
      final String[] SPRACHEN = sprachenListe();
      String handy = java.util.Locale.getDefault().getLanguage();
      for (int i = 0; i < SPRACHEN.length; i++) {
         RadioButton rb = new RadioButton(this);
         rb.setId(4000 + i);
         rb.setText(i == 0 ? T.k("konto.sprache_system") + " (" + T.sprachname(T.sprachen().contains(handy) ? handy : "en") + ")"
               : T.sprachname(SPRACHEN[i]));
         rb.setMinHeight(Ui.dp(this, 44));
         rb.setChecked(SPRACHEN[i].equals(T.einstellung()));
         sg.addView(rb);
      }
      sg.setOnCheckedChangeListener((g, id) -> spracheWaehlen(SPRACHEN[id - 4000]));
      inhalt.addView(sg);
      inhalt.addView(Ui.klein(this, T.k("app_konto.gilt_app_meldungen_dieses")));
      verbindung();
   }

   /** Sprache umstellen: lokal merken, bei Benutzeranmeldung ans Konto übertragen, Oberfläche neu aufbauen.
    *  switch language: store locally, send to the account with a user login, rebuild the UI. */
   void spracheWaehlen(String s) {
      if (s.equals(T.einstellung())) return;
      T.einstellung(this, s);
      Meldungen.kanaeleAnlegen(this);                   // Kanalnamen in der neuen Sprache / channel names
      if (e.verbunden() && "benutzer".equals(e.modus())) {
         Api api = e.api();
         hintergrund(() -> api.kontoSprache(s), r -> Toast.makeText(this, Json.str(r, "meldung"), Toast.LENGTH_SHORT).show());
      }
      setTitle(T.NAME);
      reiterZeigen("einstellungen");
   }

   /** Beim Anmelden: Sprache aus dem Konto übernehmen; ist dort keine gesetzt, die gewählte der App hinterlegen.
    *  on sign-in: take the account's language; if none is set there, store the app's choice. (im Hintergrund) */
   void spracheAbgleichen(Api api) {
      try {
         String konto = api.kontoSprache();
         if (konto != null && !konto.isEmpty() && T.sprachen().contains(konto)) {      // 0.9.1: jede Katalogsprache
            if (!konto.equals(T.einstellung())) {
               T.einstellung(getApplicationContext(), konto);
               api.sprache(konto);
            }
         } else if (!T.einstellung().isEmpty()) {
            api.kontoSprache(T.einstellung());
         }
      } catch (Exception x) {
         // älterer Dienst ohne ich/sprache: Sprache bleibt lokal / older service: language stays local
      }
   }

   void verbindung() {
      inhalt.addView(Ui.titel(this, T.k("app_konto.verbindung_zum_akku_werkzeug")));
      inhalt.addView(Ui.klein(this, T.k("app_konto.adresse_rechners_bzw_raspberry")));
      // 0.86: per Codescan verbinden (Code aus Programm, Webseite /konto oder Benutzerverwaltung)
      // 0.86: connect by scanning a code (from the program, the /konto page or user management)
      inhalt.addView(Ui.knopf(this, T.k("app_konto.code_verbinden_scannen"), v -> scannen(SCAN_KOPPLUNG)));
      inhalt.addView(Ui.klein(this, T.k("app_konto.code_anzeigen_programm_unter")));
      // 0.9.3: HTTPS-Zustand der Verbindung (gepinnte CA bzw. Hinweis) / HTTPS state of the connection
      if (!e.pin().isEmpty()) inhalt.addView(Ui.klein(this, T.k("https.app_gepinnt", "fingerabdruck",
            de.herbers.akkuwerkzeug.kern.Pinning.fingerabdruck(e.pin()))));
      else inhalt.addView(Ui.klein(this, T.k("https.app_hinweis")));
      EditText adr = Ui.feld(this, "akkuwerkzeug.local", e.adresse(), false);
      inhalt.addView(adr);
      RadioGroup rg = new RadioGroup(this);
      RadioButton rBen = new RadioButton(this), rTok = new RadioButton(this);
      rBen.setId(3001);
      rTok.setId(3002);
      rBen.setText(T.k("app_konto.benutzer_passwort"));
      rTok.setText(T.k("app_konto.zugangsschluessel_token_aus_schnitts"));
      rg.addView(rBen);
      rg.addView(rTok);
      inhalt.addView(rg);
      EditText ben = Ui.feld(this, T.k("begriffe.benutzer"), e.benutzer(), false);
      EditText pw = Ui.feld(this, T.k("konto.passwort"), "", true);
      EditText tok = Ui.feld(this, T.k("begriffe.zugangsschluessel"), "", true);
      inhalt.addView(ben);
      inhalt.addView(pw);
      inhalt.addView(tok);
      Runnable sicht = () -> {
         boolean b = rBen.isChecked();
         ben.setVisibility(b ? View.VISIBLE : View.GONE);
         pw.setVisibility(b ? View.VISIBLE : View.GONE);
         tok.setVisibility(b ? View.GONE : View.VISIBLE);
      };
      (("token".equals(e.modus())) ? rTok : rBen).setChecked(true);
      rg.setOnCheckedChangeListener((g, id) -> sicht.run());
      sicht.run();
      TextView zustand = Ui.text(this, "");
      inhalt.addView(Ui.knopf(this, T.k("app_konto.verbinden_anmelden"), v -> {
         String a = adr.getText().toString().trim();
         if (Kopplung.zerlegen(a) != null) { koppeln(a); return; }   // 0.86: Code abgetippt / code typed in
         boolean benutzer = rBen.isChecked();
         String b = ben.getText().toString().trim(), p = pw.getText().toString(), t = tok.getText().toString().trim();
         zustand.setText(T.k("app_konto.verbinde"));
         zustand.setTextColor(Color.GRAY);
         hintergrund(() -> {
            String basis = Api.lokalAufloesen(Api.basisAus(a));
            Api api = new Api(basis, benutzer ? "" : t);
            // 0.9.3: gleiche Adresse → gekoppelten Pin behalten; andere Adresse → Android-Vertrauen (Benutzer-CA)
            // 0.9.3: same address → keep the paired pin; other address → Android trust (user CA)
            String pin = basis.equals(e.basis()) ? e.pin() : "";
            api.pin(pin);
            api.sprache(T.sprache());
            String wer = "";
            if (benutzer) {
               try {
                  api.anmelden(b, p, "Android " + Build.MODEL);
               } catch (Api.Fehler f) {
                  if (f.code == 404) throw new Api.Fehler(404, T.k("app_konto.dieser_dienst_kennt_keine"));
                  // 0.9.3: Benutzeranmeldung am Rechner aus → verständlicher Hinweis, was zu tun ist
                  // 0.9.3: user sign-in off on the computer → understandable hint what to do
                  if ("benutzeranmeldung_aus".equals(f.kennung))
                     throw new Api.Fehler(f.code, T.k("app_zugang.benutzeranmeldung_aus"), f.kennung);
                  throw f;
               }
               Map<String, Object> ich = api.ich();
               wer = Json.str(ich, "name") + " (" + Json.str(ich, "rolle_text") + ")";
               e.einfach(Rolle.einfach(ich));                 // Mac-App 0.9.3: Rolle „Einfach“ / role "Simple"
            } else {
               e.einfach(false);
            }
            Map<String, Object> info = api.info();
            e.verbindung(a, basis, benutzer ? "benutzer" : "token", benutzer ? b : "", api.token());
            e.pin(pin);
            if (benutzer) spracheAbgleichen(api);      // 0.90: Sprache mit dem Konto abgleichen / sync language
            if (benutzer) Meldungen.geraetMelden(getApplicationContext());
            return Json.str(info, "app") + " " + Json.str(info, "version") + (wer.isEmpty() ? "" : " – " + wer);
         }, txt -> {
            Abholung.einrichten(this);
            netz.execute(() -> Meldungen.abholen(getApplicationContext()));   // Stand merken / remember position
            Meldungen.kanaeleAnlegen(this);
            texteNachladen();
            // Sprache kann sich geändert haben; Mac-App 0.9.3: Rolle „Einfach“ gleich auf ihre Startseite
            // language may have changed; 0.9.3: role "Simple" straight to its start page
            reiterZeigen(e.einfach() ? "einfach" : "einstellungen");
            status(T.k("app_konto.verbunden", "text", txt), false);
         }, zustand);
      }));
      inhalt.addView(zustand);
      if (e.verbunden()) {
         zustand.setText(T.k("app_konto.gespeichert", "adresse", e.adresse())
               + (e.benutzer().isEmpty() ? " · " + T.k("konto.zugangsschluessel") : " – " + T.k("konto.angemeldet_als", "benutzer", e.benutzer())));
         inhalt.addView(Ui.knopf(this, T.k("knopf.abmelden"), v -> {
            Api api = e.api();
            String id = e.geraeteId();
            boolean benutzer = "benutzer".equals(e.modus());
            netz.execute(() -> {
               try {
                  if (benutzer) { api.geraetEntfernen(id); api.abmelden(); }
               } catch (Exception x) { /* trotzdem lokal abmelden / sign out locally anyway */ }
            });
            e.abmelden();
            e.hintergrund(Einstellungen.AUS);
            Abholung.einrichten(this);
            reiterZeigen("einstellungen");
         }));
      }
      inhalt.addView(Ui.titel(this, T.k("nav.hilfe")));
      inhalt.addView(Ui.knopf(this, T.k("app_konto.anleitung_vom_akku_werkzeug"), v ->
            startActivity(new Intent(this, HilfeActivity.class))));
      inhalt.addView(Ui.klein(this, T.k("app_konto.app_benutzt_keine_google")));
      inhalt.addView(Ui.klein(this, T.NAME + " – Android " + versionsName() + " · GPL v2+"));
      // 0.90: GPL-Text (Asset LICENSE.txt, erzeugt aus src/LICENSE) / GPL text (asset generated from src/LICENSE)
      inhalt.addView(Ui.knopf(this, T.k("allgemein.lizenz") + " …", v -> lizenzZeigen()));
      // 0.9.2: Über (Dank und Ursprung, Beta, Prüfstand) und Hinweis auf eine neue App-Fassung über den Mac
      // 0.9.2: about (thanks and origin, beta, test status) and notice of a new app version via the Mac
      inhalt.addView(Ui.knopf(this, T.k("allgemein.ueber") + " …", v -> ueberZeigen()));
      if (e.verbunden() && !e.einfach()) {             // Mac-App 0.9.3: nicht in der einfachen Oberfläche
         LinearLayout neu = new LinearLayout(this);
         neu.setOrientation(LinearLayout.VERTICAL);
         inhalt.addView(neu);
         aktualisierungPruefen(neu);
      }
   }

   /** 0.9.2: Über-Fenster mit dem Text vom Mac (gleicher Wortlaut wie Programm/Webseite); ohne Verbindung aus dem
    *  eingebauten Katalog. / about dialog with the text from the Mac; without a connection from the built-in catalogue. */
   void ueberZeigen() {
      Api api = e.verbunden() ? e.api() : null;
      netz.execute(() -> {
         StringBuilder b = new StringBuilder();
         Map<String, Object> d = null;
         try { if (api != null) d = api.ueber(); } catch (Exception x) { d = null; }
         if (d != null) {
            b.append(Json.str(d, "name")).append(" – Android ").append(versionsName()).append("\n")
                  .append(Json.str(d, "kurz")).append("\n\n").append(Json.str(d, "dank_titel")).append("\n")
                  .append(Json.str(d, "dank")).append("\n");
            for (Object o : Json.arr(d.get("links"))) {
               Map<String, Object> l = Json.obj(o);
               b.append(Json.str(l, "text")).append(": ").append(Json.str(l, "url")).append("\n");
               // Mac-App 0.9.2: Archivkopie (archive.org) dazu / archived copy in addition
               if (!Json.str(l, "archiv").isEmpty())
                  b.append("  ").append(Json.str(d, "archiv_text")).append(": ").append(Json.str(l, "archiv")).append("\n");
            }
            b.append(Json.str(d, "lizenz")).append("\n\n").append(Json.str(d, "beta_titel")).append("\n")
                  .append(Json.str(d, "beta")).append("\n\n").append(Json.str(d, "pruefstand_titel")).append("\n");
            for (Object o : Json.arr(d.get("pruefstand"))) {
               Map<String, Object> p = Json.obj(o);
               b.append("• ").append(Json.str(p, "name")).append(": ").append(Json.str(p, "text")).append("\n");
            }
            b.append("\n").append(Json.str(d, "rueckmeldung"));
         } else {
            b.append(T.NAME).append(" – Android ").append(versionsName()).append("\n\n")
                  .append(T.k("ueber.dank_titel")).append("\n").append(T.k("ueber.dank")).append("\n")
                  .append(T.k("ueber.steinberg")).append(": https://www.franksteinberg.de/fstAlt/alc7t.html\n")
                  .append(T.k("ueber.siebold")).append(": https://github.com/bug400/pyalc7t\n")
                  .append(T.k("ueber.lizenz")).append("\n\n").append(T.k("ueber.beta_titel")).append("\n")
                  .append(T.k("ueber.beta")).append("\n\n").append(T.k("ueber.rueckmeldung"));
         }
         String text = b.toString();
         ui.post(() -> {
            if (isFinishing()) return;
            TextView tv = Ui.klein(this, text);
            // Links antippbar (öffnen erst auf Tippen im Browser) / links tappable (open only when tapped)
            android.text.util.Linkify.addLinks(tv, android.text.util.Linkify.WEB_URLS);
            ScrollView sv = new ScrollView(this);
            sv.setPadding(Ui.dp(this, 16), Ui.dp(this, 8), Ui.dp(this, 16), 0);
            sv.addView(tv);
            new AlertDialog.Builder(this).setTitle(T.k("allgemein.ueber")).setView(sv)
                  .setPositiveButton(T.k("knopf.schliessen"), null).show();
         });
      });
   }

   /** 0.9.2: Fragt den Mac (nie das Internet), ob es eine neue App-Fassung gibt, und zeigt Hinweis/Knopf.
    *  0.9.2: asks the Mac (never the internet) whether a new app version exists and shows notice/button. */
   void aktualisierungPruefen(LinearLayout ziel) {
      Api api = e.api();
      String meine = versionsName();
      netz.execute(() -> {
         Map<String, Object> d;
         try { d = api.aktualisierung(meine); } catch (Exception x) { return; }   // alter Dienst: still / old service
         Map<String, Object> app = Json.obj(d.get("app"));
         if (app == null || !Json.bool(app, "neu")) return;
         String fassung = Json.str(app, "fassung");
         boolean apk = Json.bool(app, "apk");
         ui.post(() -> {
            if (isFinishing()) return;
            ziel.addView(Ui.titel(this, T.k("aktualisierung.app_neu", "fassung", fassung)));
            if (apk) ziel.addView(Ui.knopf(this, T.k("aktualisierung.app_laden"), v -> appInstallieren()));
            else ziel.addView(Ui.klein(this, T.k("aktualisierung.app_am_mac")));
         });
      });
   }

   /** 0.9.2: APK vom Mac holen und dem Android-Installer übergeben – Android fragt immer nach (nie still).
    *  0.9.2: fetch the APK from the Mac and hand it to the Android installer – Android always asks (never silent). */
   void appInstallieren() {
      Api api = e.api();
      status(T.k("allgemein.laden"), false);
      hintergrundDialog(() -> {
         byte[] roh = api.appApk();
         java.io.File ordner = new java.io.File(getCacheDir(), PdfAnbieter.ORDNER);
         ordner.mkdirs();
         java.io.File f = new java.io.File(ordner, PdfAnbieter.APK);
         try (java.io.FileOutputStream o = new java.io.FileOutputStream(f)) { o.write(roh); }
         return f;
      }, f -> {
         status("", false);
         Toast.makeText(this, T.k("aktualisierung.app_bestaetigen"), Toast.LENGTH_LONG).show();
         Intent i = new Intent(Intent.ACTION_VIEW)
               .setDataAndType(PdfAnbieter.uri(PdfAnbieter.APK), "application/vnd.android.package-archive")
               .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
         try {
            startActivity(i);
         } catch (android.content.ActivityNotFoundException x) {
            hinweis(T.k("aktualisierung.titel"), x.toString());
         }
      }, T.k("aktualisierung.titel"));
   }

   /** 0.90: GPL-Text in einem Fenster zeigen. / show the GPL text in a dialog. */
   void lizenzZeigen() {
      String text;
      try (java.io.InputStream in = getAssets().open("LICENSE.txt")) {
         java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream();
         byte[] puffer = new byte[8192];
         int n;
         while ((n = in.read(puffer)) > 0) b.write(puffer, 0, n);
         text = b.toString("UTF-8");
      } catch (Exception x) {
         text = "GNU General Public License, Version 2";
      }
      TextView tv = Ui.klein(this, T.k("allgemein.lizenz_text") + "\n\n" + text);
      tv.setTypeface(android.graphics.Typeface.MONOSPACE);
      android.widget.ScrollView sv = new android.widget.ScrollView(this);
      sv.setPadding(Ui.dp(this, 16), Ui.dp(this, 8), Ui.dp(this, 16), 0);
      sv.addView(tv);
      new android.app.AlertDialog.Builder(this).setTitle(T.k("allgemein.lizenz")).setView(sv)
            .setPositiveButton(T.k("knopf.schliessen"), null).show();
   }

   String versionsName() {
      try {
         return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
      } catch (PackageManager.NameNotFoundException x) {
         return "?";
      }
   }
}
