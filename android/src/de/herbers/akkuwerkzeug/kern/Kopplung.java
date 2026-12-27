package de.herbers.akkuwerkzeug.kern;

// 0.86: Kopplungscode des Akku-Werkzeugs (DataMatrix) zerlegen und einlösen.
// Inhalt: AWV1:<adresse>[,<adresse>…]:<port>:<einmalcode> – Heimnetz-Adressen des Rechners (die bevorzugte zuerst)
// und zuletzt <rechner>.local. Das Haupt-Token steht nie darin; beim Einlösen gibt der Rechner dem Handy einen
// eigenen Schlüssel. Der Code ist einmal einlösbar – darum wird jede Adresse erst angefragt (ohne Code), und erst
// die erste erreichbare bekommt ihn.
// 0.86: parse and redeem the pairing code (DataMatrix). The main token is never in it; the computer returns a device
// key. The code is single-use, so every address is probed first and only the first reachable one receives it.

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

// Ein zerlegter Kopplungscode: Adressen, Port und Einmalcode. / a parsed pairing code: addresses, port and one-time code.
public final class Kopplung {
   public static final String PRAEFIX = "AWV1";

   public final List<String> adressen;
   public final int port;
   public final String code;

   // Nur über zerlegen() erzeugt, damit die Werte immer geprüft sind. / only created via zerlegen(), so the values are always checked.
   private Kopplung(List<String> adressen, int port, String code) {
      this.adressen = adressen;
      this.port = port;
      this.code = code;
   }

   /** Inhalt zerlegen oder null, wenn es kein Kopplungscode ist. / parse, or null if not a pairing code. */
   public static Kopplung zerlegen(String inhalt) {
      if (inhalt == null) return null;
      String[] t = inhalt.trim().split(":", -1);
      if (t.length != 4 || !PRAEFIX.equals(t[0]) || t[3].isEmpty()) return null;
      int port;
      try { port = Integer.parseInt(t[2]); } catch (NumberFormatException e) { return null; }
      if (port < 1 || port > 65535) return null;
      List<String> a = new ArrayList<>();
      for (String s : t[1].split(",")) {
         s = s.trim();
         if (!s.isEmpty() && s.matches("[A-Za-z0-9.-]{1,80}")) a.add(s);
      }
      if (a.isEmpty()) return null;
      return new Kopplung(a, port, t[3]);
   }

   /** Liefert die Basis-URL (http://adresse:port) für jede Adresse. / returns the base URL (http://address:port) for each address. */
   public List<String> basen() {
      List<String> l = new ArrayList<>();
      for (String a : adressen) l.add("http://" + a + ":" + port);
      return l;
   }

   /** Ergebnis des Einlösens. / redemption result. */
   public static final class Ergebnis {
      public final String basis, adresse, modus, benutzer, schluessel, meldung;
      Ergebnis(String basis, String adresse, Map<String, Object> m) {
         this.basis = basis;
         this.adresse = adresse;
         this.modus = Json.str(m, "modus");
         this.benutzer = Json.str(m, "benutzer");
         this.schluessel = Json.str(m, "schluessel");
         this.meldung = Json.str(m, "meldung");
      }
   }

   /**
    * Erste erreichbare Adresse suchen (GET info: 200 oder 401 = erreichbar) und dort den Code einlösen.
    * find the first reachable address (GET info: 200 or 401 = reachable) and redeem there.
    */
   public Ergebnis einloesen(String geraetename, int zeitgrenzeMs) throws IOException {
      IOException letzter = null;
      for (int i = 0; i < adressen.size(); i++) {
         String basis = Api.lokalAufloesen("http://" + adressen.get(i) + ":" + port);
         Api probe = new Api(basis, "");
         probe.zeitgrenze(zeitgrenzeMs);
         try {
            probe.info();
         } catch (Api.Fehler f) {
            if (f.code != 401 && f.code != 403) { letzter = f; continue; }
         } catch (IOException e) {
            letzter = e;
            continue;
         }
         Api api = new Api(basis, "");
         api.zeitgrenze(Math.max(zeitgrenzeMs, 8000));
         Map<String, Object> m = Json.obj(api.post("koppeln", Json.map("code", code, "name", geraetename)));
         Ergebnis e = new Ergebnis(basis, adressen.get(i) + (port == Api.STANDARD_PORT ? "" : ":" + port), m);
         if (e.schluessel.isEmpty()) throw new Api.Fehler(500, "Kein Schlüssel erhalten / no key received");
         return e;
      }
      throw letzter != null ? letzter : new IOException("Keine Adresse erreichbar / no address reachable");
   }
}
