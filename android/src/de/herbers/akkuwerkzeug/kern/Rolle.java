// Mathias Akku-Werkzeug – Android-App (Mac-App 0.9.3): Rolle „Einfach“ erkennen und die vereinfachte Oberfläche
// festlegen (welche Reiter, welche Ampelfarbe). Reiner Java-Kern ohne Android, am Mac per kern_test.sh geprüft.
// Android app (Mac app 0.9.3): recognise the role "Simple" and define the simplified interface (which tabs, which
// traffic-light colour). Plain Java core without Android, checked on the Mac with kern_test.sh.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.util.Map;

/** Rolle „Einfach“: Erkennung aus /api/v1/ich, Reiter und Ampel der einfachen Oberfläche.
 *  role "Simple": recognition from /api/v1/ich, tabs and traffic light of the simple interface. */
public final class Rolle {
   public static final String EINFACH = "einfach";
   /** Reiter der einfachen Oberfläche: Startseite und Einstellungen/Konto (Sprache, Verbindung, Abmelden).
    *  tabs of the simple interface: start page and settings/account (language, connection, sign out). */
   public static final String[][] REITER_EINFACH = {{"einfach", "w_einfach.titel"}, {"einstellungen", "nav.einstellungen_konto"}};

   private Rolle() { }

   /** True, wenn die Antwort von /api/v1/ich (oder ich/sprache) die Rolle „Einfach“ meldet: Feld „einfach“ (ab
    *  0.9.3) oder „rolle“ = "einfach". Ohne Antwort (Token-Zugang) false.
    *  true if the answer of /api/v1/ich (or ich/sprache) reports the role "Simple"; without an answer false. */
   public static boolean einfach(Map<String, Object> ich) {
      if (ich == null) return false;
      return Json.bool(ich, "einfach") || EINFACH.equals(Json.str(ich, "rolle"));
   }

   /** True für eine Ablehnung des Dienstes „in der einfachen Oberfläche nicht möglich“ (403, Kennung „einfach“) –
    *  dann wurde die Rolle inzwischen auf „Einfach“ gestellt.
    *  true for a refusal "not possible in the simple interface" (403, code "einfach") – the role was changed. */
   public static boolean einfachFehler(Throwable x) {
      return x instanceof Api.Fehler && ((Api.Fehler) x).code == 403 && EINFACH.equals(((Api.Fehler) x).kennung);
   }

   /** Welcher Reiter tatsächlich gezeigt wird: in der einfachen Oberfläche nur „einfach“ und „einstellungen“,
    *  sonst nie „einfach“. / which tab is really shown: simple UI only "einfach"/"einstellungen", otherwise never "einfach". */
   public static String reiter(boolean einfach, String gewuenscht) {
      if (einfach) return "einstellungen".equals(gewuenscht) ? gewuenscht : "einfach";
      return EINFACH.equals(gewuenscht) || gewuenscht == null ? "uebersicht" : gewuenscht;
   }

   /** Farbname aus gestaltung.toml für eine Ampel (laeuft → warnung, fertig → gut, problem → fehler, sonst rand).
    *  colour name from gestaltung.toml for a traffic light. */
   public static String farbe(String ampel) {
      if ("laeuft".equals(ampel)) return "warnung";
      if ("fertig".equals(ampel)) return "gut";
      if ("problem".equals(ampel)) return "fehler";
      return "rand";
   }
}
