// Mathias Akku-Werkzeug – Android-App (0.90)
// Texte aus dem gemeinsamen Katalog (assets/texte.json, beim Bau aus src/pyalc7t/texte/*.toml erzeugt): T.k("bereich.
// schluessel", "name", wert …). Sprache: Vorgabe Handysprache, in der App überstimmbar (Einstellungen), bei
// Benutzeranmeldung mit dem Konto abgeglichen. Eine neuere Katalogfassung vom Mac (GET /texte.json?alle=1) wird im
// App-Speicher abgelegt und über die eingebaute gelegt – nie aus dem Internet. Der Programmname bleibt deutsch.
// texts from the shared catalogue (assets/texte.json): T.k("area.key", "name", value …). Language: phone language by
// default, overridable in the app, synchronised with the account on user login. A newer catalogue from the Mac is kept
// in app storage and laid over the built-in one – never from the internet. The program name stays German.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.Context;
import android.graphics.Color;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

import de.herbers.akkuwerkzeug.kern.Texte;

// Zugriff auf die übersetzten Texte der App (nur statisch, keine Instanzen).
// Access to the translated texts of the app (static only, no instances).
public final class T {
   private T() {}

   public static final String NAME = "Mathias Akku-Werkzeug";
   static final String MAC_DATEI = "texte_mac.json";

   private static final Texte KATALOG = new Texte();
   private static volatile boolean geladen;
   private static volatile String einstellung = "";     // "" = wie Handy / like the phone, "de", "en"

   /** Katalog und Spracheinstellung laden (mehrfach aufrufbar). / load catalogue and language (idempotent). */
   public static void init(Context c) {
      if (geladen) return;
      synchronized (T.class) {
         if (geladen) return;
         Context a = c.getApplicationContext();
         try (InputStream in = a.getAssets().open("texte.json")) {
            KATALOG.eingebaut(lesen(in));
         } catch (Exception x) {
            // ohne Asset laufen die Rückfalltexte / without the asset the fallback texts are used
         }
         File f = new File(a.getFilesDir(), MAC_DATEI);
         if (f.exists()) {
            try (InputStream in = new java.io.FileInputStream(f)) {
               KATALOG.vomMac(lesen(in));
            } catch (Exception x) {
               f.delete();                                // kaputt → weg / broken → remove
            }
         }
         einstellung = new Einstellungen(a).sprache();
         geladen = true;
      }
   }

   // Ganzen Datenstrom als UTF-8-Text lesen. / read the whole stream as UTF-8 text.
   static String lesen(InputStream in) throws java.io.IOException {
      ByteArrayOutputStream b = new ByteArrayOutputStream();
      byte[] p = new byte[16384];
      int n;
      while ((n = in.read(p)) > 0) b.write(p, 0, n);
      return new String(b.toByteArray(), StandardCharsets.UTF_8);
   }

   /** Neuere Katalogfassung vom Mac ablegen, nur wenn die Version abweicht. true = übernommen.
    *  store a newer catalogue from the Mac, only if the version differs. true = taken over. */
   static boolean macFassung(Context c, String json) {
      try {
         Texte probe = new Texte();
         probe.vomMac(json);
         if (probe.version().isEmpty() || probe.version().equals(KATALOG.version())) return false;
         File f = new File(c.getApplicationContext().getFilesDir(), MAC_DATEI);
         try (FileOutputStream o = new FileOutputStream(f)) { o.write(json.getBytes(StandardCharsets.UTF_8)); }
         KATALOG.vomMac(json);
         return true;
      } catch (Exception x) {
         return false;
      }
   }

   public static String katalogVersion() { return KATALOG.version(); }

   // ------------------------------------------------------------------ Sprache / language
   /** Einstellung: "" = wie Handy, sonst Sprachcode (de, en, …). / setting: "" = like the phone, else language code. */
   public static String einstellung() { return einstellung; }

   public static void einstellung(Context c, String s) {
      einstellung = s != null && KATALOG.hatSprache(s) ? s : "";
      new Einstellungen(c).sprache(einstellung);
   }

   /** 0.9.1: vorhandene Sprachen aus dem Katalog. / available languages from the catalogue. */
   public static java.util.List<String> sprachen() { return KATALOG.sprachen(); }

   public static String sprachname(String code) { return KATALOG.sprachname(code, sprache()); }

   /** Wirksame Sprache (Code); Handysprache, wenn der Katalog sie hat, sonst Englisch.
    *  effective language (code); phone language if the catalogue has it, otherwise English. */
   public static String sprache() {
      if (!einstellung.isEmpty() && KATALOG.hatSprache(einstellung)) return einstellung;
      String h = Locale.getDefault().getLanguage();
      return KATALOG.hatSprache(h) ? h : "en";
   }

   public static boolean deutsch() { return "de".equals(sprache()); }

   // ------------------------------------------------------------------ Texte / texts
   /** Katalogtext; werte = Name, Wert, Name, Wert … / catalogue text; werte = name, value pairs. */
   public static String k(String schluessel, Object... werte) {
      return KATALOG.text(sprache(), schluessel, werte);
   }

   /** Rückfall ohne Katalogschlüssel (nur wo ein Schlüssel nicht sinnvoll ist). / fallback without a key. */
   public static String t(String de, String en) {
      return deutsch() ? de : en;
   }

   /** Wie t(), mit {platzhaltern}. / like t(), with {placeholders}. */
   public static String f(String de, String en, Object... werte) {
      return Texte.einsetzen(deutsch() ? de : en, werte);
   }

   // ------------------------------------------------------------------ Gestaltung / design
   /** Farbe aus den Gestaltungswerten („zustand.s2.farbe“), sonst Rückfall. / colour from the design values. */
   public static int farbe(String pfad, int rueckfall) {
      String w = KATALOG.wert(pfad);
      try { return w.isEmpty() ? rueckfall : Color.parseColor(w); } catch (IllegalArgumentException x) { return rueckfall; }
   }

   public static String wert(String pfad) { return KATALOG.wert(pfad); }

   // ------------------------------------------------------------------ Zahlen / numbers
   /** Zahl mit Komma bzw. Punkt je nach Sprache. / number with comma or dot depending on language. */
   /** „1 Zelle“ / „4 Zellen“ (Einzahl/Mehrzahl). / "1 cell" / "4 cells" (singular/plural). */
   public static String zellen(Object anzahl) {
      String z = String.valueOf(anzahl == null ? "" : anzahl).trim();
      return k("1".equals(z) || "1.0".equals(z) ? "app_uebersicht.zelle" : "app_uebersicht.zellen", "zellen", z);
   }

   public static String zahl(double v, int stellen) {
      return String.format("en".equals(sprache()) ? Locale.UK : new Locale(sprache()), "%." + stellen + "f", v);
   }

   // Sekunden als kurzer Text (min bzw. h + min); 0 oder ungültig wird zu einem Strich.
   // seconds as short text (min or h + min); 0 or invalid becomes a dash.
   public static String dauer(double s) {
      if (s <= 0 || Double.isNaN(s)) return "–";
      long m = Math.round(s / 60);
      return m >= 60 ? (m / 60) + " h " + (m % 60) + " min" : m + " min";
   }
}
