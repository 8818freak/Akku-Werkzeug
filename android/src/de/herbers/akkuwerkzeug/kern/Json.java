// Mathias Akku-Werkzeug – Android-App
// Kleiner JSON-Leser/-Schreiber ohne Fremdbibliotheken (org.json fehlt auf dem Mac-JDK, so bleibt der Kern testbar).
// Small JSON reader/writer without third-party libraries (keeps the core testable on a desktop JDK).
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class Json {
   private final String s;
   private int i;

   private Json(String s) { this.s = s; }

   /** Text → Map/List/String/Double/Long/Boolean/null; Reste nach dem Wert sind ein Fehler.
    *  text → plain Java objects; trailing data after the value is an error. */
   public static Object lesen(String text) {
      Json j = new Json(text);
      j.leer();
      Object o = j.wert();
      j.leer();
      if (j.i != j.s.length()) throw new IllegalArgumentException("JSON: Rest nach Ende / trailing data");
      return o;
   }

   private void leer() {
      while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++;
   }

   // Einen Wert ab Position i lesen (Art am ersten Zeichen erkannt). / read one value at position i (kind from
   // the first character).
   private Object wert() {
      if (i >= s.length()) throw new IllegalArgumentException("JSON: Ende / unexpected end");
      char c = s.charAt(i);
      if (c == '{') return objekt();
      if (c == '[') return liste();
      if (c == '"') return text();
      if (s.startsWith("true", i)) { i += 4; return Boolean.TRUE; }
      if (s.startsWith("false", i)) { i += 5; return Boolean.FALSE; }
      if (s.startsWith("null", i)) { i += 4; return null; }
      return zahl();
   }

   // Objekt {…} lesen; die Reihenfolge der Schlüssel bleibt erhalten. / read an object {…}; key order is kept.
   private Map<String, Object> objekt() {
      Map<String, Object> m = new LinkedHashMap<>();
      i++; leer();
      if (s.charAt(i) == '}') { i++; return m; }
      while (true) {
         leer();
         String k = text();
         leer();
         if (s.charAt(i) != ':') throw new IllegalArgumentException("JSON: ':' erwartet / expected");
         i++; leer();
         m.put(k, wert());
         leer();
         char c = s.charAt(i++);
         if (c == '}') return m;
         if (c != ',') throw new IllegalArgumentException("JSON: ',' erwartet / expected");
      }
   }

   // Liste […] lesen, die Werte bleiben in der Reihenfolge. / read a list […]; the values stay in order.
   private List<Object> liste() {
      List<Object> l = new ArrayList<>();
      i++; leer();
      if (s.charAt(i) == ']') { i++; return l; }
      while (true) {
         leer();
         l.add(wert());
         leer();
         char c = s.charAt(i++);
         if (c == ']') return l;
         if (c != ',') throw new IllegalArgumentException("JSON: ',' erwartet / expected");
      }
   }

   // Zeichenkette mit Escapes lesen (\\uXXXX als einzelnes UTF-16-Zeichen, Ersatzpaare bleiben zwei Zeichen).
   // read a string with escapes (\\uXXXX as one UTF-16 char, surrogate pairs stay two chars).
   private String text() {
      if (s.charAt(i) != '"') throw new IllegalArgumentException("JSON: '\"' erwartet / expected");
      i++;
      StringBuilder b = new StringBuilder();
      while (true) {
         char c = s.charAt(i++);
         if (c == '"') return b.toString();
         if (c != '\\') { b.append(c); continue; }
         char e = s.charAt(i++);
         switch (e) {
            case 'n': b.append('\n'); break;
            case 't': b.append('\t'); break;
            case 'r': b.append('\r'); break;
            case 'b': b.append('\b'); break;
            case 'f': b.append('\f'); break;
            case 'u': b.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; break;
            default: b.append(e);
         }
      }
   }

   // Zahl lesen: ganze Zahlen als Long, sonst (oder bei Überlauf) als Double.
   // read a number: integers as Long, otherwise (or on overflow) as Double.
   private Object zahl() {
      int a = i;
      while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) i++;
      String t = s.substring(a, i);
      if (t.isEmpty()) throw new IllegalArgumentException("JSON: Wert erwartet / value expected");
      if (t.indexOf('.') < 0 && t.indexOf('e') < 0 && t.indexOf('E') < 0) {
         try { return Long.parseLong(t); } catch (NumberFormatException x) { /* zu groß / too big */ }
      }
      return Double.parseDouble(t);
   }

   // ------------------------------------------------------------------ Schreiben / writing
   // Java-Objekt wird zu kompaktem JSON-Text ohne Leerzeichen. / Java object → compact JSON text without spaces.
   public static String schreiben(Object o) {
      StringBuilder b = new StringBuilder();
      schreiben(b, o);
      return b.toString();
   }

   // Rekursiv schreiben; NaN/Unendlich werden zu null, Unbekanntes wird als Text (toString) geschrieben.
   // write recursively; NaN/infinity become null, anything unknown is written as text (toString).
   @SuppressWarnings("unchecked")
   private static void schreiben(StringBuilder b, Object o) {
      if (o == null) b.append("null");
      else if (o instanceof String) textSchreiben(b, (String) o);
      else if (o instanceof Boolean || o instanceof Integer || o instanceof Long) b.append(o);
      else if (o instanceof Number) {
         double d = ((Number) o).doubleValue();
         b.append(Double.isFinite(d) ? String.valueOf(d) : "null");
      } else if (o instanceof Map) {
         b.append('{');
         boolean erst = true;
         for (Map.Entry<String, Object> e : ((Map<String, Object>) o).entrySet()) {
            if (!erst) b.append(',');
            erst = false;
            textSchreiben(b, e.getKey());
            b.append(':');
            schreiben(b, e.getValue());
         }
         b.append('}');
      } else if (o instanceof List) {
         b.append('[');
         boolean erst = true;
         for (Object x : (List<Object>) o) {
            if (!erst) b.append(',');
            erst = false;
            schreiben(b, x);
         }
         b.append(']');
      } else textSchreiben(b, o.toString());
   }

   // Zeichenkette mit Anführungszeichen und Escapes schreiben (Steuerzeichen als \\u00XX).
   // write a string with quotes and escapes (control characters as \\u00XX).
   private static void textSchreiben(StringBuilder b, String t) {
      b.append('"');
      for (int k = 0; k < t.length(); k++) {
         char c = t.charAt(k);
         if (c == '"' || c == '\\') b.append('\\').append(c);
         else if (c == '\n') b.append("\\n");
         else if (c == '\r') b.append("\\r");
         else if (c == '\t') b.append("\\t");
         else if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
         else b.append(c);
      }
      b.append('"');
   }

   // ------------------------------------------------------------------ Zugriffshilfen / access helpers
   @SuppressWarnings("unchecked")
   public static Map<String, Object> obj(Object o) {
      return o instanceof Map ? (Map<String, Object>) o : new LinkedHashMap<>();
   }

   @SuppressWarnings("unchecked")
   public static List<Object> arr(Object o) {
      return o instanceof List ? (List<Object>) o : new ArrayList<>();
   }

   // Wert als Text; ganzzahlige Double ohne „.0“, fehlender Wert = leerer Text. / value as text; whole-number
   // doubles without „.0“, missing value = empty text.
   public static String str(Map<String, Object> m, String k) {
      Object o = m.get(k);
      if (o == null) return "";
      if (o instanceof Double && ((Double) o) == Math.rint((Double) o) && Math.abs((Double) o) < 1e15)
         return String.valueOf(((Double) o).longValue());
      return o.toString();
   }

   // Wert als Zahl, sonst die Vorgabe. / value as number, otherwise the default.
   public static double num(Map<String, Object> m, String k, double vorgabe) {
      Object o = m.get(k);
      return o instanceof Number ? ((Number) o).doubleValue() : vorgabe;
   }

   public static boolean bool(Map<String, Object> m, String k) {
      return Boolean.TRUE.equals(m.get(k));
   }

   /** Bequemer Aufbau aus Schlüssel-Wert-Paaren: Json.map("a", 1, "b", "x"). / convenient builder from
    *  key-value pairs; an odd last argument is ignored. */
   public static Map<String, Object> map(Object... kv) {
      Map<String, Object> m = new LinkedHashMap<>();
      for (int k = 0; k + 1 < kv.length; k += 2) m.put((String) kv[k], kv[k + 1]);
      return m;
   }
}
