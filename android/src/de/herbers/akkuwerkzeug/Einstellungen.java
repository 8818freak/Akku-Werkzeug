// Mathias Akku-Werkzeug – Android-App
// Gespeicherte Einstellungen (nur auf dem Handy, privat für die App). Ab Werk: keine Adresse, keine Abholung.
// stored settings (on the phone only, app-private). Factory default: no address, no background fetching.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.UUID;

import de.herbers.akkuwerkzeug.kern.Api;

public final class Einstellungen {
   /** Meldungsarten wie im Desktop-Programm (meldungen.ARTEN). / notification kinds as in the desktop program. */
   public static final String[] ARTEN = {"fertig", "fehler", "warnung", "lotse", "erinnerung", "system"};

   /** Name einer Meldungsart aus dem gemeinsamen Katalog (meldungsart.*). / kind name from the shared catalogue. */
   public static String artName(String art) {
      switch (art) {
         case "fertig": case "fehler": case "warnung": case "lotse": case "erinnerung": case "system":
            return T.k("meldungsart." + art);
         default: return art;
      }
   }

   /** Hintergrund-Abholung: aus (ab Werk), sparsam (Android-Aufgabe ~15 min), schnell (Dienst, 1 min).
    *  background fetching: off (default), economical (~15 min job), fast (service, 1 min). */
   public static final String AUS = "aus", SPARSAM = "sparsam", SCHNELL = "schnell";

   private final SharedPreferences p;

   public Einstellungen(Context c) {
      p = c.getApplicationContext().getSharedPreferences("akkuwerkzeug", Context.MODE_PRIVATE);
   }

   public String adresse() { return p.getString("adresse", ""); }
   /** Basis-URL (ggf. mit per mDNS aufgelöster IP). / base URL (maybe with mDNS-resolved IP). */
   public String basis() { return p.getString("basis", ""); }
   public String token() { return p.getString("token", ""); }
   public String benutzer() { return p.getString("benutzer", ""); }
   /** "benutzer" oder "token". / "benutzer" (user login) or "token" (machine key). */
   public String modus() { return p.getString("modus", "benutzer"); }
   public String hintergrund() { return p.getString("hintergrund", AUS); }
   public long seit() { return p.getLong("seit", -1); }
   public String ruhe() { return p.getString("ruhe", ""); }
   public String letzteMeldungen() { return p.getString("meldungsliste", "[]"); }
   public String zuletztGescannt() { return p.getString("gescannt", ""); }
   /** 0.90: Sprache der App: "" = wie Handy, "de", "en". / app language: "" = like the phone. */
   public String sprache() { return p.getString("sprache", ""); }
   public void sprache(String s) { p.edit().putString("sprache", s == null ? "" : s).apply(); }
   /** 0.9.2: bewußt gewählter Etikettendrucker ("" = Vorwahl vom Rechner). / deliberately chosen label printer. */
   public String etikettendrucker() { return p.getString("etikettendrucker", ""); }
   public void etikettendrucker(String s) { p.edit().putString("etikettendrucker", s == null ? "" : s).apply(); }
   public int abstandSchnellS() { return Math.max(30, p.getInt("abstand_schnell", 60)); }

   public boolean art(String art) {
      // Vorgabe wie für neue Benutzer im Desktop-Programm: nur fertig und fehlgeschlagen
      // default as for new users in the desktop program: only finished and failed
      return p.getBoolean("art_" + art, art.equals("fertig") || art.equals("fehler"));
   }

   public boolean verbunden() { return !basis().isEmpty() && !token().isEmpty(); }

   public String geraeteId() {
      String id = p.getString("geraete_id", "");
      if (id.isEmpty()) {
         id = "android-" + UUID.randomUUID().toString().substring(0, 13);
         p.edit().putString("geraete_id", id).apply();
      }
      return id;
   }

   // Verbindungsdaten speichern; bei anderem Dienst oder Benutzer Meldungszähler und -liste zurücksetzen,
   // damit keine fremden Meldungen gezeigt werden.
   // store the connection data; with another service or user the message counter and list are reset so that
   // no foreign messages are shown.
   public void verbindung(String adresse, String basis, String modus, String benutzer, String token) {
      boolean neu = !basis.equals(basis()) || !benutzer.equals(benutzer());
      SharedPreferences.Editor e = p.edit().putString("adresse", adresse).putString("basis", basis)
            .putString("modus", modus).putString("benutzer", benutzer).putString("token", token);
      if (neu) e.putLong("seit", -1).putString("meldungsliste", "[]");   // neuer Dienst: Zähler zurück / reset
      e.apply();
   }

   /** 0.9.3: Pin der eigenen CA des Rechners (leer = normales Android-Vertrauen). / pin of the computer's own CA. */
   public String pin() { return p.getString("pin", ""); }
   public void pin(String s) { p.edit().putString("pin", s == null ? "" : s).apply(); }

   public void abmelden() { p.edit().putString("token", "").putLong("seit", -1).putBoolean("einfach", false).apply(); }
   /** Mac-App 0.9.3: angemeldeter Benutzer hat die Rolle „Einfach“ (vereinfachte Oberfläche). Gemerkt, damit die App
    *  auch vor der ersten Antwort richtig startet; bei jeder Anmeldung und beim Start neu abgeglichen.
    *  0.9.3: the signed-in user has the role "Simple"; remembered so the app starts right before the first answer. */
   public boolean einfach() { return p.getBoolean("einfach", false); }
   public void einfach(boolean an) { p.edit().putBoolean("einfach", an).apply(); }
   public void hintergrund(String h) { p.edit().putString("hintergrund", h).apply(); }
   public void seit(long s) { p.edit().putLong("seit", s).apply(); }
   public void ruhe(String r) { p.edit().putString("ruhe", r).apply(); }
   public void art(String art, boolean an) { p.edit().putBoolean("art_" + art, an).apply(); }
   public void letzteMeldungen(String json) { p.edit().putString("meldungsliste", json).apply(); }
   public void zuletztGescannt(String s) { p.edit().putString("gescannt", s).apply(); }

   /** API-Zugang mit gespeicherter Adresse und Schlüssel. / API client with stored address and key. */
   public Api api() {
      Api a = new Api(basis(), token());
      a.pin(pin());                                 // 0.9.3: https mit gekoppelter CA / https with the paired CA
      a.sprache(T.sprache());                       // 0.90: Sprache der App für alle Aufrufe / app language for all calls
      return a;
   }
}
