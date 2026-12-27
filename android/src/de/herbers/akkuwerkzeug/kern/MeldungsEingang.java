// Mathias Akku-Werkzeug – Android-App
// Logik der Meldungsabholung ohne Android (am Mac testbar): neue Meldungen seit der letzten id holen, beim ersten Mal
// nur den Stand merken, nach einem neu aufgesetzten Dienst (letzte < seit) neu beginnen, Arten je Handy filtern.
// fetch logic without Android (testable on the Mac): new entries since the last id, first time only remember the
// position, restart after a reset service (letzte < seit), filter kinds per phone.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;

/** Reine Hilfsklasse für das Abholen der Meldungen vom Dienst; keine Instanzen.
 *  Pure helper class for fetching the notifications from the service; no instances. */
public final class MeldungsEingang {
   private MeldungsEingang() {}

   /** Ergebnis eines Abholens. / Result of one fetch. */
   public static final class Ergebnis {
      /** Anzuzeigende Meldungen (Art erlaubt). / notifications to show (kind allowed). */
      public final List<Map<String, Object>> zeigen = new ArrayList<>();
      /** Alle neuen Meldungen (auch abgewählte, für die Liste in der App). / all new entries (for the in-app list). */
      public final List<Map<String, Object>> neu = new ArrayList<>();
      /** Neuer Stand für das nächste Abholen. / new position for the next fetch. */
      public long seit;
   }

   /** seit &lt; 0 = noch nie abgeholt. / seit &lt; 0 = never fetched. */
   public static Ergebnis abholen(Api api, long seit, String geraetId, Predicate<String> artErlaubt) throws IOException {
      return abholen(api, seit, geraetId, artErlaubt, 0);
   }

   /** 0.86: mit Long-Poll (wartenS &gt; 0; beim allerersten Abholen wird nicht gewartet).
    *  with long poll (wartenS &gt; 0; no waiting on the very first fetch). */
   public static Ergebnis abholen(Api api, long seit, String geraetId, Predicate<String> artErlaubt, int wartenS)
         throws IOException {
      Map<String, Object> m = api.meldungen(Math.max(0, seit), geraetId, seit < 0 ? 0 : wartenS);
      long letzte = (long) Json.num(m, "letzte", 0);
      Ergebnis e = new Ergebnis();
      // DE: Erstes Abholen oder Dienst neu aufgesetzt (Zähler kleiner als unser Stand) → nur Stand übernehmen,
      //     damit nicht alle alten Meldungen auf einmal erscheinen.
      // EN: first fetch or service reset (counter below our position) → only take the position, so that
      //     old notifications do not all pop up at once.
      if (seit < 0 || letzte < seit) {
         e.seit = letzte;
         return e;
      }
      long hoechste = seit;
      for (Object o : Json.arr(m.get("meldungen"))) {
         Map<String, Object> x = Json.obj(o);
         long id = (long) Json.num(x, "id", 0);
         if (id <= seit) continue;
         hoechste = Math.max(hoechste, id);
         e.neu.add(x);
         if (artErlaubt.test(Json.str(x, "art"))) e.zeigen.add(x);
      }
      e.seit = Math.max(hoechste, letzte);
      return e;
   }
}
