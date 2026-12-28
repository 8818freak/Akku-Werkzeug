// Mathias Akku-Werkzeug – Android-App
// Zugriff auf die HTTP/JSON-Schnittstelle /api/v1 des Akku-Werkzeugs (Desktop-Programm, Dienst, Pi).
// Spricht NUR mit der eingetragenen Adresse – kein Internet, keine Updateprüfung, keine Fremddienste.
// Access to the /api/v1 HTTP/JSON interface. Talks ONLY to the configured address – no internet, no update check.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

public class Api {
   public static final int STANDARD_PORT = 8657;

   /** Fehler mit HTTP-Code und Text des Dienstes. 0.9.3: dazu die Kennung „code“ der Antwort (z. B.
    *  „benutzeranmeldung_aus“, „passwort_warnung“), leer wenn keine.
    *  error with HTTP code and the service's message. 0.9.3: plus the answer's "code" identifier, empty if none. */
   public static class Fehler extends IOException {
      public final int code;
      public final String kennung;
      public Fehler(int code, String text) { this(code, text, ""); }
      public Fehler(int code, String text, String kennung) {
         super(text); this.code = code; this.kennung = kennung == null ? "" : kennung;
      }
   }

   /** 0.9.3: Fehler aus einer JSON-Fehlerantwort bilden (Text „meldung“ bzw. „fehler“, Kennung „code“).
    *  0.9.3: build the error from a JSON error answer (text "meldung" or "fehler", identifier "code"). */
   public static Fehler fehlerAus(int code, Object antwort) {
      Map<String, Object> m = Json.obj(antwort);
      String t = Json.str(m, "meldung");
      if (t.isEmpty()) t = Json.str(m, "fehler");
      if (t.isEmpty()) t = "HTTP " + code;
      return new Fehler(code, t, Json.str(m, "code"));
   }

   private final String basis;      // z. B. / e.g. http://192.168.1.5:8657
   private volatile String token;
   private int zeitgrenzeMs = 8000;
   // 0.86: Sprache der Texte des Dienstes nach Handysprache (HttpURLConnection schickt von selbst keine)
   // 0.86: language of the service's texts after the phone language (HttpURLConnection sends none by itself)
   private String sprache = "de".equals(java.util.Locale.getDefault().getLanguage()) ? "de" : "en";

   public Api(String basis, String token) {
      this.basis = basis;
      this.token = token == null ? "" : token;
   }

   // 0.9.3: Pin der eigenen CA des Rechners (beim Koppeln per Code gemerkt; leer = Android-Vertrauen)
   // 0.9.3: pin of the computer's own CA (remembered when pairing by code; empty = Android trust)
   private volatile String pin = "";
   public void pin(String p) { pin = p == null ? "" : p; }
   public String pin() { return pin; }

   /** 0.9.3: Verbindung öffnen, bei https mit Pin. / open a connection, with the pin for https. */
   private HttpURLConnection oeffnen(URL u) throws IOException {
      HttpURLConnection c = (HttpURLConnection) u.openConnection();
      Pinning.anwenden(c, pin);
      return c;
   }

   public String basis() { return basis; }
   public void token(String t) { token = t == null ? "" : t; }
   public String token() { return token; }
   public void zeitgrenze(int ms) { zeitgrenzeMs = ms; }
   public void sprache(String s) { sprache = "en".equals(s) ? "en" : "de"; }
   public String sprache() { return sprache; }

   /**
    * Eingabe („akkuwerkzeug.local“, „192.168.1.5“, „http://pi:8657/“) → Basis-URL ohne Schrägstrich am Ende.
    * Nur http/https, Standardport 8657. / user input → base URL; only http/https, default port 8657.
    */
   public static String basisAus(String eingabe) {
      String t = eingabe == null ? "" : eingabe.trim();
      if (t.isEmpty()) throw new IllegalArgumentException("Adresse fehlt / address missing");
      if (!t.contains("://")) t = "http://" + t;
      URL u;
      try { u = new URL(t); } catch (IOException e) { throw new IllegalArgumentException("Adresse ungültig / invalid address"); }
      String p = u.getProtocol();
      if (!p.equals("http") && !p.equals("https")) throw new IllegalArgumentException("Nur http/https / only http/https");
      String host = u.getHost();
      if (host == null || host.isEmpty()) throw new IllegalArgumentException("Adresse ungültig / invalid address");
      int port = u.getPort() > 0 ? u.getPort() : (p.equals("https") ? 443 : STANDARD_PORT);
      if (host.contains(":") && !host.startsWith("[")) host = "[" + host + "]";
      return p + "://" + host + ":" + port;
   }

   /**
    * Löst „name.local“ über mDNS auf, wenn das System es nicht kann (ältere Android-Fassungen), und setzt die
    * IP-Adresse in die Basis-URL ein. Andere Namen bleiben unverändert.
    * resolves "name.local" via mDNS if the system cannot, and puts the IP into the base URL.
    */
   public static String lokalAufloesen(String basisUrl) {
      try {
         URL u = new URL(basisUrl);
         String host = u.getHost();
         if (!host.toLowerCase().endsWith(".local")) return basisUrl;
         try {
            InetAddress.getByName(host);
            return basisUrl;                       // System kann es / system resolves it
         } catch (IOException e) { /* weiter mit mDNS / continue with mDNS */ }
         String ip = Mdns.aufloesen(host, 2000);
         if (ip == null) return basisUrl;
         return u.getProtocol() + "://" + ip + ":" + u.getPort();
      } catch (IOException e) {
         return basisUrl;
      }
   }

   // ------------------------------------------------------------------ Grundlagen / basics
   public Object get(String pfad) throws IOException { return anfrage("GET", pfad, null, zeitgrenzeMs); }

   public Object post(String pfad, Map<String, Object> daten) throws IOException {
      return anfrage("POST", pfad, Json.schreiben(daten == null ? Json.map() : daten), zeitgrenzeMs);
   }

   public static String kodieren(String s) {
      try { return URLEncoder.encode(s, "UTF-8"); } catch (IOException e) { return s; }
   }

   /** 0.90: Pfad mit Sprache (?lang=), damit Texte und Meldungen in der Sprache der App kommen.
    *  path with language (?lang=) so texts and notifications come in the app's language. */
   String mitSprache(String pfad) {
      return pfad + (pfad.contains("?") ? "&" : "?") + "lang=" + sprache;
   }

   private Object anfrage(String methode, String pfad, String koerper, int lesezeitMs) throws IOException {
      URL u = new URL(basis + "/api/v1/" + mitSprache(pfad));
      HttpURLConnection c = oeffnen(u);              // 0.9.3: mit Pin / with the pin
      try {
         c.setInstanceFollowRedirects(false);      // nie woandershin folgen / never follow elsewhere
         c.setConnectTimeout(zeitgrenzeMs);
         c.setReadTimeout(Math.max(zeitgrenzeMs, lesezeitMs));
         c.setRequestMethod(methode);
         c.setUseCaches(false);
         c.setRequestProperty("Accept", "application/json");
         c.setRequestProperty("User-Agent", "AkkuWerkzeug-Android");
         c.setRequestProperty("Accept-Language", sprache);
         if (!token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
         if (koerper != null) {
            byte[] b = koerper.getBytes(StandardCharsets.UTF_8);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            c.setFixedLengthStreamingMode(b.length);
            try (OutputStream o = c.getOutputStream()) { o.write(b); }
         }
         int code = c.getResponseCode();
         InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
         String text = in == null ? "" : lesen(in);
         Object o;
         try {
            o = text.isEmpty() ? null : Json.lesen(text);
         } catch (RuntimeException e) {
            if (code >= 400) throw new Fehler(code, "HTTP " + code);
            throw new Fehler(code, "Antwort ist kein JSON / response is not JSON");
         }
         if (code >= 400) throw fehlerAus(code, o);
         return o;
      } finally {
         c.disconnect();
      }
   }

   /** 0.90: Binärdaten holen (PDF), höchstens maxBytes; Fehler mit dem Text des Dienstes.
    *  0.90: fetch binary data (PDF), at most maxBytes; errors with the service's text. */
   public byte[] holeBytes(String pfad, int maxBytes) throws IOException {
      HttpURLConnection c = oeffnen(new URL(basis + "/api/v1/" + mitSprache(pfad)));
      try {
         c.setInstanceFollowRedirects(false);
         c.setConnectTimeout(zeitgrenzeMs);
         c.setReadTimeout(Math.max(zeitgrenzeMs, 130000));    // PDF erzeugen dauert / creating the PDF takes time
         c.setRequestProperty("User-Agent", "AkkuWerkzeug-Android");
         c.setRequestProperty("Accept-Language", sprache);
         if (!token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
         int code = c.getResponseCode();
         if (code >= 400) {
            InputStream f = c.getErrorStream();
            String t = f == null ? "" : lesen(f);
            String m = "HTTP " + code;
            try { m = Json.str(Json.obj(Json.lesen(t)), "meldung"); if (m.isEmpty()) m = "HTTP " + code; }
            catch (RuntimeException x) { /* kein JSON / no JSON */ }
            throw new Fehler(code, m);
         }
         ByteArrayOutputStream b = new ByteArrayOutputStream();
         byte[] puffer = new byte[16384];
         int n;
         try (InputStream in = c.getInputStream()) {
            while ((n = in.read(puffer)) > 0) {
               if (b.size() + n > maxBytes) throw new IOException("Antwort zu groß / response too large");
               b.write(puffer, 0, n);
            }
         }
         return b.toByteArray();
      } finally {
         c.disconnect();
      }
   }

   /** 0.90: gemeinsamer Textkatalog beider Sprachen (ohne Anmeldung, nur von der eingetragenen Adresse).
    *  0.90: shared catalogue of both languages (no login needed, only from the configured address). */
   public String texteJson() throws IOException {
      HttpURLConnection c = oeffnen(new URL(basis + "/texte.json?alle=1"));
      try {
         c.setInstanceFollowRedirects(false);
         c.setConnectTimeout(zeitgrenzeMs);
         c.setReadTimeout(zeitgrenzeMs);
         c.setRequestProperty("User-Agent", "AkkuWerkzeug-Android");
         int code = c.getResponseCode();
         if (code >= 400) throw new Fehler(code, "HTTP " + code);
         return lesen(c.getInputStream());
      } finally {
         c.disconnect();
      }
   }

   /** Antwort als UTF-8-Text lesen; Schutz: mehr als 8 MB werden abgebrochen.
    *  Reads the reply as UTF-8 text; safety limit: more than 8 MB is aborted. */
   private static String lesen(InputStream in) throws IOException {
      ByteArrayOutputStream b = new ByteArrayOutputStream();
      byte[] puffer = new byte[8192];
      int n;
      int summe = 0;
      while ((n = in.read(puffer)) > 0) {
         summe += n;
         if (summe > 8 * 1024 * 1024) throw new IOException("Antwort zu groß / response too large");
         b.write(puffer, 0, n);
      }
      in.close();
      return new String(b.toByteArray(), StandardCharsets.UTF_8);
   }

   // ------------------------------------------------------------------ Anmeldung / login
   /** Benutzeranmeldung; liefert den Schlüssel und merkt ihn sich. / user login; returns and stores the key. */
   public String anmelden(String benutzer, String passwort, String geraetename) throws IOException {
      Map<String, Object> m = Json.obj(post("anmelden", Json.map("benutzer", benutzer, "passwort", passwort,
            "name", geraetename, "dauerhaft", true)));
      String s = Json.str(m, "schluessel");
      if (s.isEmpty()) throw new Fehler(500, "Kein Schlüssel erhalten / no key received");
      token = s;
      return s;
   }

   public void abmelden() throws IOException { post("abmelden", Json.map()); }

   public Map<String, Object> info() throws IOException { return Json.obj(get("info")); }
   /** 0.9.2: Über-Inhalt (Dank und Ursprung, Beta, Prüfstand). / about content (thanks and origin, beta, test status). */
   public Map<String, Object> ueber() throws IOException { return Json.obj(get("ueber")); }
   /** 0.9.2: Unterlagen und Artikel eines Treibers (aus der Datei am Mac; die App ruft die Links nie selbst ab).
    *  0.9.2: documents and articles of a driver (from the file on the Mac; the app never fetches the links). */
   public Map<String, Object> unterlagen(String treiber) throws IOException {
      return Json.obj(get("unterlagen?treiber=" + kodieren(treiber)));
   }
   /** 0.9.2: Stand der Updateprüfung am Mac (der Mac fragt im Internet, nie die App).
    *  0.9.2: state of the update check on the Mac (the Mac asks the internet, never the app). */
   public Map<String, Object> aktualisierung(String appFassung) throws IOException {
      return Json.obj(get("aktualisierung?app=" + kodieren(appFassung)));
   }
   /** 0.9.2: am Mac geladene APK abholen (höchstens 200 MB). / fetch the APK downloaded on the Mac (max. 200 MB). */
   public byte[] appApk() throws IOException { return holeBytes("aktualisierung/app.apk", 200 * 1024 * 1024); }
   public Map<String, Object> ich() throws IOException { return Json.obj(get("ich")); }
   public Map<String, Object> status() throws IOException { return Json.obj(get("status")); }
   public Map<String, Object> erinnerungen() throws IOException { return Json.obj(get("erinnerungen")); }

   public Map<String, Object> scan(String text) throws IOException {
      return Json.obj(get("scan?text=" + kodieren(text)));
   }

   /** Akkuliste (ab Desktop 0.8.5); null, wenn ein älterer Dienst sie nicht kennt.
    *  battery list (from desktop 0.8.5); null if an older service does not know it. */
   public List<Object> akkus() throws IOException {
      try {
         return Json.arr(Json.obj(get("akkus")).get("akkus"));
      } catch (Fehler f) {
         if (f.code == 404) return null;
         throw f;
      }
   }

   // ------------------------------------------------------------------ 0.90: Akkuliste, Detail, Einsatzort, Typsuche
   /** 0.90: Akkuliste sortiert/gefiltert im Dienst. param = fertige Parameter („sort=…&richtung=…&chemie=…“), ansicht =
    *  gemerkte Ansicht nehmen (ohne eigene Angaben), merken = diese Ansicht merken.
    *  0.90: battery list sorted/filtered in the service; ansicht = use the remembered view, merken = remember it. */
   public Map<String, Object> akkuListe(String param, boolean ansicht, boolean merken) throws IOException {
      String p = "akkus?" + (param == null ? "" : param);
      if (ansicht) p += "&ansicht=1";
      if (merken) p += "&merken=1";
      return Json.obj(get(p.replace("?&", "?")));
   }

   /** Parameter aus Paaren bauen (leere Werte fallen weg). / build parameters from pairs (empty values dropped). */
   public static String parameter(Map<String, String> werte) {
      StringBuilder b = new StringBuilder();
      for (Map.Entry<String, String> x : werte.entrySet()) {
         if (x.getValue() == null || x.getValue().isEmpty()) continue;
         if (b.length() > 0) b.append('&');
         b.append(x.getKey()).append('=').append(kodieren(x.getValue()));
      }
      return b.toString();
   }

   /** Akkunummer als Pfadteil: „:“ bleibt (AW:12), der Dienst dekodiert %xx im Pfad nicht.
    *  battery number as a path segment: ":" stays (AW:12); the service does not decode %xx in the path. */
   static String pfadTeil(String nr) {
      return kodieren(nr == null ? "" : nr.trim()).replace("%3A", ":").replace("+", "%20");
   }

   public Map<String, Object> akkuAnsicht() throws IOException { return Json.obj(get("akkus/ansicht")); }

   public Map<String, Object> akkuDetail(String nr) throws IOException {
      return Json.obj(get("akkus/" + pfadTeil(nr)));
   }

   /** Kurve eines Vorgangs (null = letzter). / curve of a process (null = last one). */
   public Map<String, Object> akkuKurve(String nr, Object vorgang) throws IOException {
      return Json.obj(get("akkus/" + pfadTeil(nr) + "/kurve" + (vorgang == null ? "" : "?vorgang=" + vorgang)));
   }

   /** Prüfprotokoll (Akkubericht) als PDF. / test report as PDF. */
   public byte[] akkuBericht(String nr) throws IOException {
      return holeBytes("akkus/" + pfadTeil(nr) + "/bericht", 20 * 1024 * 1024);
   }

   public Map<String, Object> einsatzortSetzen(String nr, String ort) throws IOException {
      return Json.obj(post("akkus/" + pfadTeil(nr) + "/einsatzort", Json.map("einsatzort", ort == null ? "" : ort)));
   }

   public Map<String, Object> akkuBearbeiten(String nr, Map<String, Object> daten) throws IOException {
      return Json.obj(post("akkus/" + pfadTeil(nr) + "/bearbeiten", daten));
   }

   public List<Object> einsatzorte() throws IOException { return Json.arr(Json.obj(get("einsatzorte")).get("einsatzorte")); }

   /** „Wo steckt Akku X?“ / „Was steckt in Y?“ / where is battery X, what is in Y. */
   public Map<String, Object> wo(String text) throws IOException { return Json.obj(get("wo?text=" + kodieren(text))); }

   /** Akkutyp-Suche mit Rangfolge; param = fertige Parameter. / battery type search with ranking. */
   public Map<String, Object> typSuche(String param) throws IOException {
      return Json.obj(get("akkutypen/suche?" + (param == null ? "" : param)));
   }

   /** Sprache des Benutzerkontos ("" = wie Handy). / language of the user account. */
   public String kontoSprache() throws IOException { return Json.str(Json.obj(get("ich/sprache")), "sprache"); }

   public Map<String, Object> kontoSprache(String s) throws IOException {
      return Json.obj(post("ich/sprache", Json.map("sprache", s == null ? "" : s)));
   }

   public Map<String, Object> kanal(String gid, int kanal, String aktion, Map<String, Object> daten) throws IOException {
      return Json.obj(post(gid + "/k" + kanal + "/" + aktion, daten));
   }

   // ------------------------------------------------------------------ Ladelotse / charging pilot
   public Map<String, Object> lotseEinstellungen() throws IOException { return Json.obj(get("lotse/einstellungen")); }

   public Map<String, Object> lotseVorschlag(String akku, String zweck) throws IOException {
      return Json.obj(get("lotse/vorschlag?akku=" + kodieren(akku) + "&zweck=" + kodieren(zweck)));
   }

   public Map<String, Object> lotsePruefen(String akku, String zweck, String gid, int kanal) throws IOException {
      return Json.obj(post("lotse/pruefen", Json.map("akku", akku, "zweck", zweck, "geraet", gid, "kanal", kanal)));
   }

   /** „Leg los“ – nur nach ausdrücklicher Bestätigung in der Oberfläche aufrufen. / only after explicit confirmation. */
   public Map<String, Object> lotseStart(String akku, String zweck, String gid, int kanal, String meldungAn)
         throws IOException {
      return Json.obj(post("lotse/start", Json.map("akku", akku, "zweck", zweck, "geraet", gid, "kanal", kanal,
            "bestaetigt", true, "meldung_an", meldungAn)));
   }

   public Map<String, Object> lotseWarten(String akku, String zweck, String gid, int kanal) throws IOException {
      return lotseWarten(akku, zweck, gid, kanal, false);
   }

   /** 0.86: verbindung = warten, bis das ausgeschaltete Gerät verbunden ist. / wait until the device is connected. */
   public Map<String, Object> lotseWarten(String akku, String zweck, String gid, int kanal, boolean verbindung)
         throws IOException {
      return Json.obj(post("lotse/warten", Json.map("akku", akku, "zweck", zweck, "geraet", gid, "kanal", kanal,
            "verbindung", verbindung)));
   }

   /** 0.86: begonnenen Vorgang abbrechen; stoppen = Kanal stoppen (braucht „steuern“). / abort a process. */
   public Map<String, Object> lotseAbbrechen(String akku, boolean stoppen) throws IOException {
      return Json.obj(post("lotse/abbrechen", Json.map("akku", akku, "stoppen", stoppen)));
   }

   /** Mac-App 0.9.2: eigenen Namen, Aufstellort und Kanalnamen eines Ladegeräts setzen (Recht „steuern“);
    *  id = Merk-ID (m…) oder Geräte-ID (g1); null-Felder bleiben unverändert, "" löscht.
    *  Mac app 0.9.2: set own name, location and channel names of a charger (right "steuern"); null fields stay
    *  unchanged, "" deletes. */
   public Map<String, Object> geraetBenennen(String id, String anzeigename, String ort, Map<String, Object> kanalnamen)
         throws IOException {
      Map<String, Object> d = Json.map();
      if (anzeigename != null) d.put("anzeigename", anzeigename);
      if (ort != null) d.put("ort", ort);
      if (kanalnamen != null) d.put("kanalnamen", kanalnamen);
      return Json.obj(post("geraete/" + kodieren(id == null ? "" : id) + "/name", d));
   }

   /** 0.86: Ladegeräte mit Merk-Status (eigen/leih); null bei älterem Dienst. / chargers with status. */
   public Map<String, Object> geraete() throws IOException {
      try {
         return Json.obj(get("geraete"));
      } catch (Fehler f) {
         if (f.code == 404) return null;
         throw f;
      }
   }

   public Map<String, Object> lotsePlaene() throws IOException { return Json.obj(get("lotse/plaene")); }

   // Mac-App 0.9.3: Rolle „Einfach“ – Startseite (Kacheln mit Ampel, eigene Pläne), Vorschlag, Start, Quittung
   // 0.9.3: role "Simple" – start page (tiles with traffic light, own plans), suggestion, start, acknowledgement
   /** Kacheln mit Ampel und eigene Pläne. / tiles with traffic light and own plans. */
   public Map<String, Object> einfachStand() throws IOException { return Json.obj(get("einfach/stand")); }

   /** Gescannten Text auflösen und EINEN Kanal mit dem Programm des Lotsen vorschlagen. / resolve and suggest one channel. */
   public Map<String, Object> einfachVorschlag(String text) throws IOException {
      return Json.obj(get("einfach/vorschlag?akku=" + kodieren(text)));
   }

   /** Spannung prüfen und mit dem Programm des Lotsen starten. / check the voltage and start with the pilot's program. */
   public Map<String, Object> einfachStart(String akku, String gid, int kanal) throws IOException {
      return Json.obj(post("einfach/start", Json.map("akku", akku, "geraet", gid, "kanal", kanal)));
   }

   /** „Akku fertig – herausnehmen“ bestätigen. / acknowledge "battery done – remove it". */
   public Map<String, Object> einfachQuittieren(String gid, int kanal) throws IOException {
      return Json.obj(post("einfach/quittieren", Json.map("geraet", gid, "kanal", kanal)));
   }

   // ------------------------------------------------------------------ Gastakkus / guest batteries
   public Map<String, Object> gastListe() throws IOException { return Json.obj(get("gast/liste")); }
   public Map<String, Object> gastTypen() throws IOException { return Json.obj(get("gast/typen")); }

   /** Gastakku anlegen; liefert die vergebene Nummer. / Creates a guest battery; returns the assigned number. */
   public String gastAnlegen(Object vorlageId, Object akkutyp, Object zellen, Object cnenn, String besitzer,
                             String notiz, String bezeichnung) throws IOException {
      Map<String, Object> m = Json.obj(post("gast/anlegen", Json.map("vorlage_id", vorlageId, "akkutyp", akkutyp,
            "zellen", zellen, "cnenn", cnenn, "besitzer", besitzer, "notiz", notiz, "bezeichnung", bezeichnung)));
      return Json.str(m, "nummer");
   }

   // ------------------------------------------------------------------ App 0.88: Akku anlegen / create battery
   /** App 0.88: Formularwerte zum Anlegen (Akkutypen, Chemien, Profile, Bauformen, nächste Nummer, Etikett-Wahl);
    *  null, wenn ein älterer Dienst (vor Mac-App 0.8.8) die Schnittstelle nicht kennt.
    *  0.88: form values for creating; null if an older service (before Mac app 0.8.8) does not know it. */
   public Map<String, Object> akkuAuswahl() throws IOException {
      try {
         return Json.obj(get("akkus/auswahl"));
      } catch (Fehler f) {
         if (f.code == 404) return null;
         throw f;
      }
   }

   /** App 0.88: neuen Akkutyp (Vorlage) anlegen; Pflicht name, akkutyp, zellen, cnenn. Leere Werte bitte weglassen.
    *  0.88: create a battery type; required name, akkutyp, zellen, cnenn. Leave out empty values. */
   public Map<String, Object> akkuTypAnlegen(Map<String, Object> daten) throws IOException {
      return Json.obj(post("akkus/typ", daten));
   }

   /** App 0.88: neuen Akku anlegen (vorlage_id oder vorlage_kennung; nummer leer = niedrigste freie).
    *  0.88: create a battery (vorlage_id or vorlage_kennung; empty number = lowest free one). */
   public Map<String, Object> akkuNeu(Map<String, Object> daten) throws IOException {
      return Json.obj(post("akkus/neu", daten));
   }

   // ------------------------------------------------------------------ App 0.88: Etiketten / labels
   /** Eingerichtete Drucker (Schalter und Recht „drucken“ nötig, sonst 403 mit Text).
    *  configured printers (switch and right "drucken" needed, else 403 with text). */
   public List<Object> drucker() throws IOException {
      return Json.arr(Json.obj(get("drucker")).get("drucker"));
   }

   /** Etiketten drucken; ungerade = doppelt | sammeln | leer (null = Einstellung am Mac).
    *  print labels; ungerade = doppelt | sammeln | leer (null = setting on the Mac). */
   public Map<String, Object> etikettDrucken(List<String> nummern, String drucker, String ungerade) throws IOException {
      Map<String, Object> d = Json.map("akkus", new java.util.ArrayList<Object>(nummern), "drucker",
            drucker == null ? "" : drucker);
      if (ungerade != null && !ungerade.isEmpty()) d.put("ungerade", ungerade);
      return Json.obj(post("etikett", d));
   }

   public Map<String, Object> warteschlange() throws IOException { return Json.obj(get("etikett/warteschlange")); }

   public Map<String, Object> warteschlangeDrucken(String drucker) throws IOException {
      return Json.obj(post("etikett/warteschlange/drucken", Json.map("drucker", drucker == null ? "" : drucker)));
   }

   public Map<String, Object> warteschlangeLeeren() throws IOException {
      return Json.obj(post("etikett/warteschlange/leeren", Json.map()));
   }

   // ------------------------------------------------------------------ Meldungen / notifications
   public Map<String, Object> meldungen(long seit, String geraetId) throws IOException {
      return meldungen(seit, geraetId, 0);
   }

   /** 0.86: Long-Poll – wartenS &gt; 0 hält die Anfrage bis zu wartenS Sekunden offen (Dienst höchstens 55 s);
    *  die Lesezeitgrenze ist dann wartenS + 15 s (mindestens 60 s). / long poll: wartenS &gt; 0 keeps the request open
    *  for up to wartenS seconds (the service allows at most 55 s); the read timeout is then wartenS + 15 s (≥ 60 s). */
   public Map<String, Object> meldungen(long seit, String geraetId, int wartenS) throws IOException {
      String p = "meldungen?seit=" + seit;
      if (geraetId != null && !geraetId.isEmpty()) p += "&geraet=" + kodieren(geraetId);
      if (wartenS > 0) p += "&warten=" + wartenS;
      int lesezeit = wartenS > 0 ? Math.max(60000, (wartenS + 15) * 1000) : zeitgrenzeMs;
      return Json.obj(anfrage("GET", p, null, lesezeit));
   }

   /** Dieses Handy beim Dienst anmelden bzw. ändern (Name, Meldungsarten, Ruhezeit).
    *  Registers or updates this phone at the service (name, notification kinds, quiet time). */
   public Map<String, Object> geraetSetzen(String id, String name, Map<String, Object> arten, String ruhe)
         throws IOException {
      return Json.obj(post("ich/geraet", Json.map("id", id, "name", name, "arten", arten, "ruhe", ruhe == null ? "" : ruhe)));
   }

   public Map<String, Object> geraetEntfernen(String id) throws IOException {
      return Json.obj(post("ich/geraet_entfernen", Json.map("id", id)));
   }
}
