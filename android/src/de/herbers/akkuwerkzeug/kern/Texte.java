// Mathias Akku-Werkzeug – Android-App (0.90)
// Gemeinsamer Textkatalog DE/EN ohne Android: liest texte.json (beim Bau aus src/pyalc7t/texte/*.toml erzeugt bzw.
// vom Mac nachgeladen), schlägt Schlüssel „bereich.schluessel“ nach und setzt {platzhalter} ein.
// Eine neuere Fassung vom Mac wird ÜBER die eingebaute gelegt: fehlende Schlüssel kommen weiter aus dem Asset.
// shared text catalogue DE/EN without Android: reads texte.json (generated at build time or reloaded from the Mac),
// looks up keys and fills in {placeholders}. A newer version from the Mac is laid OVER the built-in one.
// 0.9.1: beliebig viele Sprachen (je Sprache ein Ordner texte/<code>/ am Mac); Liste "sprachen" im Katalog, fehlende
// Schlüssel → Englisch → Deutsch. / any number of languages; list "sprachen" in the catalogue, missing keys →
// English → German.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Textkatalog aller Sprachen und die Gestaltungswerte. / text catalogue of all languages and the design values. */
public final class Texte {
   private final Map<String, Map<String, String>> sprachen = new LinkedHashMap<>();
   private final Map<String, String[]> namen = new LinkedHashMap<>();   // code → {name, name_de, name_en}
   private final Map<String, String> de = tabelle("de"), en = tabelle("en");
   private Map<String, Object> gestaltung = new HashMap<>();
   private String version = "", versionMac = "";

   /** Lädt den eingebauten Katalog (Asset) mit Version und Gestaltungswerten.
       Loads the built-in catalogue (asset) with version and design values. */
   public void eingebaut(String json) {
      Map<String, Object> m = Json.obj(Json.lesen(json));
      uebernehmen(m);
      version = Json.str(m, "version");
      if (m.get("gestaltung") != null) gestaltung = Json.obj(m.get("gestaltung"));
   }

   /** Katalog vom Mac darüberlegen (GET /texte.json?alle=1). / lay the Mac's catalogue over it. */
   public void vomMac(String json) {
      Map<String, Object> m = Json.obj(Json.lesen(json));
      if (m.get("de") == null || m.get("en") == null) throw new IllegalArgumentException("kein Katalog / no catalogue");
      uebernehmen(m);
      versionMac = Json.str(m, "version");
   }

   private Map<String, String> tabelle(String code) {
      Map<String, String> t = sprachen.get(code);
      if (t == null) { t = new HashMap<>(); sprachen.put(code, t); }
      return t;
   }

   /** Übernimmt Sprachliste und Texte; vorhandene Schlüssel werden überschrieben, andere bleiben (Überlagerung).
       Takes over the language list and texts; existing keys are overwritten, others stay (overlay). */
   private void uebernehmen(Map<String, Object> m) {
      if (!namen.containsKey("de")) namen.put("de", new String[]{"Deutsch", "Deutsch", "German"});
      if (!namen.containsKey("en")) namen.put("en", new String[]{"English", "Englisch", "English"});
      Object liste = m.get("sprachen");
      if (liste instanceof List) {
         for (Object o : (List<?>) liste) {
            Map<String, Object> s = Json.obj(o);
            String code = Json.str(s, "code");
            if (code.isEmpty()) continue;
            String name = Json.str(s, "name");
            namen.put(code, new String[]{name.isEmpty() ? code : name, Json.str(s, "name_de"), Json.str(s, "name_en")});
         }
      }
      for (String code : new ArrayList<>(namen.keySet())) {
         if (m.get(code) == null) continue;
         Map<String, String> t = tabelle(code);
         for (Map.Entry<String, Object> x : Json.obj(m.get(code)).entrySet()) t.put(x.getKey(), String.valueOf(x.getValue()));
      }
   }

   /** 0.9.1: vorhandene Sprachen (Codes), de und en zuerst. / available languages (codes), de and en first. */
   public List<String> sprachen() { return new ArrayList<>(namen.keySet()); }

   /** Anzeigename: Eigenname, dahinter der Name in der Anzeigesprache. / display name: native name + name in UI language. */
   public String sprachname(String code, String anzeige) {
      String[] n = namen.get(code);
      if (n == null) return code;
      // Mac-App 0.9.3: nur der Eigenname (Deutsch, English …) in jeder Oberflächensprache
      // 0.9.3: only the native name (Deutsch, English …) in every UI language
      return n[0];
   }

   public boolean hatSprache(String code) { return namen.containsKey(code); }

   /** Version des eingebauten bzw. nachgeladenen Katalogs. / version of the built-in or reloaded catalogue. */
   public String version() { return versionMac.isEmpty() ? version : versionMac; }
   public String versionEingebaut() { return version; }
   public int anzahl() { return de.size(); }
   public boolean hat(String schluessel) { return de.containsKey(schluessel); }
   public Map<String, Object> gestaltung() { return gestaltung; }

   /** Text in der Sprache; fehlt er dort → Englisch → Deutsch → Schlüssel selbst. werte = Name, Wert, Name, Wert …
    *  text in the language; missing → English → German → the key itself. werte = name, value, name, value … */
   public String text(String sprache, String schluessel, Object... werte) {
      Map<String, String> haupt = sprachen.get(sprache);
      String t = haupt == null ? null : haupt.get(schluessel);
      if (t == null) t = en.get(schluessel);
      if (t == null) t = de.get(schluessel);
      if (t == null) t = schluessel;
      return einsetzen(t, werte);
   }

   /** Setzt für {name} die Werte ein (Paare Name, Wert; null wird leer).
       Replaces {name} by the values (pairs name, value; null becomes empty). */
   public static String einsetzen(String t, Object... werte) {
      if (werte == null || werte.length < 2 || t.indexOf('{') < 0) return t;
      String r = t;
      for (int i = 0; i + 1 < werte.length; i += 2) {
         r = r.replace("{" + werte[i] + "}", werte[i + 1] == null ? "" : String.valueOf(werte[i + 1]));
      }
      return r;
   }

   /** Gestaltungswert per Pfad, z. B. „zustand.s2.farbe“ oder „farbe.primaer“; "" wenn unbekannt.
    *  design value by path, e.g. "zustand.s2.farbe"; "" if unknown. */
   public String wert(String pfad) {
      Object o = gestaltung;
      for (String teil : pfad.split("\\.")) {
         if (!(o instanceof Map)) return "";
         o = ((Map<?, ?>) o).get(teil);
      }
      return o == null || o instanceof Map ? "" : String.valueOf(o);
   }
}
