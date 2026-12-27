// Mathias Akku-Werkzeug – Android-App: Logiktest des Kerns gegen einen lokal gestarteten Desktop-Dienst
// (test/dienst_testlauf.py, Emulatoren, nur 127.0.0.1). / logic test of the core against a local desktop service.
package de.herbers.akkuwerkzeug.kern;

import java.util.List;
import java.util.Map;

public class ApiTest {
   static int fehler = 0;

   static void pruefe(boolean b, String text) {
      System.out.println((b ? "ok    " : "FEHLER ") + text);
      if (!b) fehler++;
   }

   /** Status abfragen wie die App (alle 500 ms), bis der Kanal läuft bzw. nicht mehr läuft.
    *  poll the status like the app until the channel runs / no longer runs. */
   static boolean warteAufKanal(Api api, String gid, int nr, boolean laeuft, long frist) throws Exception {
      long ende = System.currentTimeMillis() + frist;
      while (System.currentTimeMillis() < ende) {
         for (Object go : Json.arr(api.status().get("geraete"))) {
            Map<String, Object> g = Json.obj(go);
            if (!gid.equals(Json.str(g, "id"))) continue;
            for (Object ko : Json.arr(g.get("kanaele"))) {
               Map<String, Object> k = Json.obj(ko);
               if ((int) Json.num(k, "nr", 0) == nr && Json.bool(k, "laeuft") == laeuft) return true;
            }
         }
         Thread.sleep(500);
      }
      return false;
   }

   static List<String> nummern(Map<String, Object> r) {
      List<String> l = new java.util.ArrayList<>();
      for (Object o : Json.arr(r.get("akkus"))) l.add(Json.str(Json.obj(o), "nummer"));
      return l;
   }

   /** 0.90: Akkuliste sortiert/gefiltert, Ansicht merken, Detail, Kurve, Prüfprotokoll, Einsatzort/Wo, Bearbeiten,
    *  Akkutyp-Suche, Textkatalog, Sprache je Konto. Testdaten aus test/dienst_testlauf.py (testdaten()).
    *  0.90: list sorted/filtered, remembered view, detail, curve, report, place of use/where, edit, type search,
    *  catalogue, language per account. */
   static void neu090(String basis, Api api, String token) throws Exception {
      // Liste sortiert / list sorted
      Map<String, Object> r = api.akkuListe("sort=zustand&richtung=ab&herkunft=alle", false, false);
      List<String> n = nummern(r);
      pruefe(n.size() >= 5 && "12".equals(n.get(0)), "Liste nach Zustand absteigend, zuerst 12: " + n);
      Map<String, Object> erster = Json.obj(Json.arr(r.get("akkus")).get(0));
      pruefe(Json.num(erster, "zustand_prozent", 0) == 96, "Zustand 12 = 96 % (" + erster.get("zustand_prozent") + ")");
      pruefe("Fernbedienung Rolladen 1 Wohnzimmer".equals(Json.str(erster, "einsatzort")), "Einsatzort in der Liste");
      Map<String, Object> letzter = Json.obj(Json.arr(r.get("akkus")).get(n.size() - 1));
      pruefe(letzter.get("zustand_prozent") == null, "Akkus ohne Zustand stehen am Ende (" + Json.str(letzter, "nummer") + ")");
      pruefe("zustand".equals(Json.str(r, "sort")) && "ab".equals(Json.str(r, "richtung")), "Antwort nennt sort/richtung");
      Map<String, Object> aw = Json.obj(r.get("auswahl"));
      pruefe(!Json.arr(aw.get("chemie")).isEmpty() && Json.arr(aw.get("einsatzorte")).contains("Küchenuhr"),
            "auswahl: Chemien und Einsatzorte " + aw.get("einsatzorte"));
      List<String> auf = nummern(api.akkuListe("sort=nummer&richtung=auf", false, false));
      List<String> ab = nummern(api.akkuListe("sort=nummer&richtung=ab", false, false));
      java.util.Collections.reverse(ab);
      pruefe(auf.equals(ab), "nummer auf = nummer ab umgekehrt");
      // Filter / filters
      Map<String, String> f = new java.util.LinkedHashMap<>();
      f.put("einsatzort", "Küche");
      pruefe(nummern(api.akkuListe(Api.parameter(f), false, false)).equals(java.util.Arrays.asList("13")), "Filter Einsatzort „Küche“ → 13");
      pruefe(nummern(api.akkuListe("chemie=Li-Ion", false, false)).equals(java.util.Arrays.asList("20")), "Filter Chemie Li-Ion → 20");
      pruefe(nummern(api.akkuListe("zustand=g3", false, false)).equals(java.util.Arrays.asList("13")), "Filter Zustand g3 → 13");
      List<String> gaeste = nummern(api.akkuListe("herkunft=gast", false, false));
      boolean alleG = !gaeste.isEmpty();
      for (String g : gaeste) alleG &= g.startsWith("G");
      pruefe(alleG && gaeste.contains("G-001"), "Filter nur Gastakkus " + gaeste);
      pruefe(!nummern(api.akkuListe("", false, false)).contains("G-001"), "Vorgabe: nur eigene (ohne G-001)");
      pruefe(nummern(api.akkuListe("suche=Taschenlampe", false, false)).equals(java.util.Arrays.asList("20")), "Freitext Taschenlampe → 20");
      pruefe(nummern(api.akkuListe("faellig=ueberfaellig&einsatzort=-&chemie=Li-Ion", false, false)).isEmpty(), "kombinierte Filter");
      pruefe(nummern(api.akkuListe("einsatzort=-", false, false)).contains("A0123"), "Filter ohne Einsatzort („-“) → A0123");
      // Ansicht merken / remember the view
      api.akkuListe("sort=einsatzort&richtung=ab&chemie=NiMH", false, true);
      Map<String, Object> an = api.akkuAnsicht();
      pruefe("einsatzort".equals(Json.str(an, "sort")) && "ab".equals(Json.str(an, "richtung"))
            && "NiMH".equals(Json.str(Json.obj(an.get("filter")), "chemie")), "Ansicht gemerkt: " + an);
      Map<String, Object> ga = api.akkuListe("grenze=100", true, false);
      pruefe("einsatzort".equals(Json.str(ga, "sort")) && !nummern(ga).contains("20"), "ansicht=1 liefert die gemerkte Ansicht");
      api.akkuListe("sort=nummer&richtung=auf", false, true);
      pruefe("nummer".equals(Json.str(api.akkuAnsicht(), "sort")), "Ansicht zurückgesetzt");
      // Detail / detail
      Map<String, Object> d = api.akkuDetail("12");
      Map<String, Object> st = Json.obj(d.get("stamm")), zu = Json.obj(d.get("zustand"));
      pruefe("12".equals(Json.str(st, "nummer")) && "Eneloop AA 2000".equals(Json.str(st, "akkutyp")), "Detail Stammdaten 12");
      pruefe(Json.num(zu, "zustand_prozent", 0) == 96 && Json.num(zu, "zyklen", 0) == 2, "Detail Zustand 96 %, 2 Zyklen");
      pruefe(Json.arr(d.get("vorgaenge")).size() == 2 && d.get("letzter_vorgang") != null, "Detail Vorgänge + letzter_vorgang");
      pruefe(Json.bool(d, "darf_aendern"), "Verwalter darf ändern");
      pruefe("12".equals(Json.str(Json.obj(api.akkuDetail("AW:12").get("stamm")), "nummer")), "Detail über Etikett-Text AW:12");
      try {
         api.akkuDetail("XYZ999");
         pruefe(false, "unbekannter Akku → 404");
      } catch (Api.Fehler x) {
         pruefe(x.code == 404, "unbekannter Akku → 404");
      }
      Api en = new Api(basis, api.token());
      en.sprache("en");
      Map<String, Object> ge = Json.obj(Json.obj(en.akkuDetail("12").get("zustand")).get("gesundheit"));
      pruefe("good".equals(Json.str(ge, "wort")), "lang=en: Bewertung englisch („" + Json.str(ge, "wort") + "“)");
      // Kurve / curve
      Map<String, Object> k = api.akkuKurve("12", null);
      List<Object> pk = Json.arr(k.get("punkte"));
      boolean neg = false, pos = false;
      for (Object o : pk) { double i = ((Number) Json.arr(o).get(2)).doubleValue(); neg |= i < 0; pos |= i > 0; }
      pruefe(Json.bool(k, "vorhanden") && pk.size() > 100 && neg && pos, "Kurve: " + pk.size() + " Punkte, Entladen negativ");
      pruefe(!Json.bool(api.akkuKurve("13", null), "vorhanden"), "Akku ohne Meßdatei: keine Kurve");
      // Prüfprotokoll / test report (ohne Qt im Testlauf meist 501 / mostly 501 without Qt)
      try {
         byte[] pdf = api.akkuBericht("12");
         pruefe(pdf.length > 100 && new String(pdf, 0, 4, "ISO-8859-1").equals("%PDF"), "Prüfprotokoll-PDF " + pdf.length + " Bytes");
      } catch (Api.Fehler x) {
         pruefe(x.code == 501 || x.code == 500, "Prüfprotokoll ohne Qt: " + x.code + " " + x.getMessage());
      }
      // Einsatzort und wo / place of use and where
      Map<String, Object> eo = api.einsatzortSetzen("A0123", "Werkstatt Regal 3");
      pruefe(Json.bool(eo, "ok") && "Werkstatt Regal 3".equals(Json.str(eo, "einsatzort")), "Einsatzort gesetzt: " + Json.str(eo, "meldung"));
      pruefe(api.einsatzorte().contains("Werkstatt Regal 3"), "Einsatzorte enthalten den neuen Ort");
      Map<String, Object> wo = api.wo("A0123");
      pruefe("Werkstatt Regal 3".equals(Json.str(Json.obj(wo.get("akku")), "einsatzort")), "wo steckt A0123 → Werkstatt Regal 3");
      Map<String, Object> was = api.wo("Werkstatt");
      boolean drin = false;
      for (Object o : Json.arr(was.get("orte"))) for (Object x : Json.arr(Json.obj(o).get("akkus")))
         drin |= "A0123".equals(Json.str(Json.obj(x), "nummer"));
      pruefe(drin, "was steckt in „Werkstatt“ → A0123");
      Map<String, String> ff = new java.util.LinkedHashMap<>();
      ff.put("einsatzort", "Regal");
      pruefe(nummern(api.akkuListe(Api.parameter(ff), false, false)).contains("A0123"), "Liste nach neuem Einsatzort gefiltert");
      api.einsatzortSetzen("A0123", "");
      pruefe(Json.str(Json.obj(api.akkuDetail("A0123").get("stamm")), "einsatzort").isEmpty(), "Einsatzort entfernt");
      Api tok = new Api(basis, token);
      try {
         tok.einsatzortSetzen("A0123", "x");
         pruefe(false, "Token ohne Schalter „akkus“ darf Einsatzort nicht setzen");
      } catch (Api.Fehler x) {
         pruefe(x.code == 403, "Token ohne Schalter „akkus“ → 403 (" + x.getMessage() + ")");
      }
      pruefe(!Json.bool(tok.akkuDetail("12"), "darf_aendern"), "Token: darf_aendern false");
      Api betr = new Api(basis, "");
      betr.anmelden("gast", "gast-gast-gast", "Betrachter-Handy");
      try {
         betr.akkuBearbeiten("13", Json.map("notiz", "x"));
         pruefe(false, "Betrachter darf nicht bearbeiten");
      } catch (Api.Fehler x) {
         pruefe(x.code == 403, "Betrachter darf nicht bearbeiten (403)");
      }
      // Bearbeiten / edit
      Map<String, Object> be = api.akkuBearbeiten("13", Json.map("notiz", "aus dem Android-Test", "kaufdatum", "2024-02-03",
            "haendler", "Testladen", "preis", 4.5));
      Map<String, Object> st13 = Json.obj(api.akkuDetail("13").get("stamm"));
      pruefe(Json.bool(be, "ok") && "aus dem Android-Test".equals(Json.str(st13, "notiz")) && "2024-02-03".equals(Json.str(st13, "kaufdatum")),
            "Bearbeiten gespeichert: " + Json.str(be, "meldung"));
      try {
         api.akkuBearbeiten("13", Json.map("kaufdatum", "3.2.2024"));
         pruefe(false, "falsches Kaufdatum → 400");
      } catch (Api.Fehler x) {
         pruefe(x.code == 400, "falsches Kaufdatum → 400 (" + x.getMessage() + ")");
      }
      // Akkutyp-Suche / type search
      Map<String, Object> ts = api.typSuche("chemie=3&bauform=AA&kapazitaet_von=1900&kapazitaet_bis=2100&quelle=alle&grenze=50");
      List<Object> tr = Json.arr(ts.get("treffer"));
      pruefe(!tr.isEmpty(), "Typsuche: " + tr.size() + " Treffer (" + Json.str(ts, "anzahl") + ")");
      boolean absteigend = true, exaktZuerst = true, merkmale = true;
      double vorher = 101;
      boolean exaktVorbei = false;
      for (Object o : tr) {
         Map<String, Object> t = Json.obj(o);
         double q = Json.num(t, "quote", 0);
         absteigend &= q <= vorher + 1e-9;
         vorher = q;
         if (!Json.bool(t, "exakt")) exaktVorbei = true;
         else exaktZuerst &= !exaktVorbei;
         merkmale &= !Json.arr(t.get("merkmale")).isEmpty();
      }
      pruefe(absteigend && exaktZuerst && merkmale, "Typsuche: exakte zuerst, dann absteigend, Merkmale je Treffer");
      Map<String, Object> t0 = Json.obj(tr.get(0));
      pruefe(Json.str(t0, "name").contains("Eneloop") || Json.bool(t0, "exakt"), "bester Treffer: " + Json.str(t0, "name")
            + " " + Json.str(t0, "quote") + " %");
      Map<String, Object> leer = api.typSuche("quelle=alle");
      pruefe(Json.bool(leer, "fehlt") && !Json.str(leer, "meldung").isEmpty(), "Typsuche ohne Merkmal: " + Json.str(leer, "meldung"));
      pruefe(Json.str(en.typSuche("quelle=alle"), "meldung").startsWith("Please"), "Typsuche-Meldung englisch mit lang=en");
      Map<String, Object> eig = api.typSuche("chemie=4&quelle=eigene");
      boolean nurEigen = true;
      for (Object o : Json.arr(eig.get("treffer"))) nurEigen &= "eigen".equals(Json.str(Json.obj(o), "quelle"));
      pruefe(nurEigen && !Json.arr(eig.get("treffer")).isEmpty(), "Typsuche nur eigene");
      // Textkatalog / catalogue (ohne Anmeldung / without login)
      String tj = new Api(basis, "").texteJson();
      Texte kat = new Texte();
      kat.vomMac(tj);
      pruefe(!kat.version().isEmpty() && kat.hat("nav.auswertung") && kat.hat("app_akkus.wo_steckt"),
            "texte.json vom Dienst: Version " + kat.version() + ", " + kat.anzahl() + " Texte");
      pruefe("Analysis".equals(kat.text("en", "nav.auswertung")), "Katalog vom Dienst englisch");
      // Sprache je Konto / language per account
      Map<String, Object> sp = api.kontoSprache("en");
      pruefe(Json.bool(sp, "ok") && "en".equals(api.kontoSprache()), "Kontosprache en gespeichert: " + Json.str(sp, "meldung"));
      pruefe("Language saved.".equals(Json.str(sp, "meldung")), "Meldung in der neuen Sprache");
      api.kontoSprache("");
      pruefe("".equals(api.kontoSprache()), "Kontosprache zurück auf „wie Handy“");
      try {
         api.kontoSprache("fr");
         pruefe(false, "ungültige Sprache abgelehnt");
      } catch (Api.Fehler x) {
         pruefe(x.code == 400, "ungültige Sprache → 400");
      }
      try {
         tok.kontoSprache();
         pruefe(false, "Token hat keine Kontosprache");
      } catch (Api.Fehler x) {
         pruefe(x.code == 403, "Token hat keine Kontosprache (403)");
      }
      // Meldungen in der Sprache des Aufrufers / notifications in the caller's language
      Map<String, Object> mde = api.meldungen(0, ""), men = en.meldungen(0, "");
      pruefe(mde.get("meldungen") != null && men.get("meldungen") != null, "Meldungen mit lang=de/en abrufbar");
   }

   public static void main(String[] a) throws Exception {
      String basis = Api.basisAus(a[0]);
      boolean[][] aw12 = (boolean[][]) KernTest.matrizen(a[1]).get(0)[1];

      // Anmeldung / login
      Api api = new Api(basis, "");
      try {
         api.anmelden("mathias", "falsch-falsch", "Test");
         pruefe(false, "falsches Paßwort abgelehnt");
      } catch (Api.Fehler f) {
         pruefe(f.code == 400 || f.code == 401, "falsches Paßwort abgelehnt (" + f.code + " " + f.getMessage() + ")");
      }
      String tok = api.anmelden("mathias", "geheim-geheim", "Android-Test");
      pruefe(tok.length() >= 16, "Anmeldung liefert Schlüssel");
      Map<String, Object> ich = api.ich();
      pruefe("mathias".equals(Json.str(ich, "name")), "ich = mathias (" + Json.str(ich, "rolle_text") + ")");
      Map<String, Object> info = api.info();
      pruefe(Json.str(info, "version").startsWith("0."), "info Version " + Json.str(info, "version"));

      // Übersicht / overview
      Map<String, Object> st = api.status();
      List<Object> g = Json.arr(st.get("geraete"));
      pruefe(g.size() == 2, "zwei Emulator-Geräte im Status");
      pruefe(Json.arr(Json.obj(g.get(0)).get("kanaele")).size() >= 1, "Kanäle vorhanden");

      // Scan: Etikett rendern → eigener Dekoder → /scan / render label → own decoder → /scan
      // wie die Kamera: mehrere Vorschaubilder (anderes Rauschen), bis eines gelesen ist
      // like the camera: several preview frames (different noise) until one is read
      String gelesen = null;
      int bilder = 0;
      java.util.Random z = new java.util.Random(7);
      while (gelesen == null && bilder < 5) {
         int[] bild = KernTest.rendern(aw12, 640, 480, 5, 23, true, z);
         gelesen = DataMatrixSucher.suchenGrau(bild, 640, 480);
         bilder++;
      }
      pruefe("AW:12".equals(gelesen), "Etikett aus dem Bild gelesen: " + gelesen + " (Bild " + bilder + ")");
      Map<String, Object> sc = api.scan(gelesen == null ? "AW:12" : gelesen);
      pruefe("akku".equals(Json.str(sc, "art")) && "12".equals(Json.str(sc, "nummer")), "Scan löst Akku 12 auf");
      // 0.86: Akkuliste gibt es seit Desktop 0.8.5 / battery list exists since desktop 0.8.5
      List<Object> akl = api.akkus();
      boolean a0123 = false;
      if (akl != null) for (Object o : akl) a0123 |= "A0123".equals(Json.str(Json.obj(o), "nummer"));
      pruefe(akl != null && a0123, "Akkuliste vorhanden, enthält A0123");

      // 0.86: englische Texte per Accept-Language / English texts via Accept-Language
      Api apiEn = new Api(basis, api.token());
      apiEn.sprache("en");
      pruefe("Charging pilot".equals(Json.str(apiEn.lotseEinstellungen(), "name")), "Accept-Language en → „Charging pilot“");
      pruefe("Ladelotse".equals(Json.str(api.lotseEinstellungen(), "name")) || !"de".equals(api.sprache()),
            "Accept-Language de → „Ladelotse“");

      // 0.86: Geräteliste mit Merk-Status / device list with remembered status
      Map<String, Object> gl = api.geraete();
      List<Object> gll = gl == null ? new java.util.ArrayList<>() : Json.arr(gl.get("geraete"));
      pruefe(gll.size() == 2, "Geräteliste: " + gll.size() + " Geräte");
      boolean frage = false;
      for (Object o : gll) frage |= Json.bool(Json.obj(o), "frage_offen");
      pruefe(frage, "neue Geräte: Frage „eigenes Gerät?“ offen");
      Map<String, Object> gm = Json.obj(api.post("geraete/merken", Json.map("geraet", "g2", "merken", "eigen")));
      pruefe("eigen".equals(Json.str(Json.obj(gm.get("geraet")), "merken")), "Verwalter merkt g2 als eigenes Gerät");
      // Mac-App 0.9.2: eigener Name und Aufstellort / own name and location
      Map<String, Object> gb = api.geraetBenennen("g2", "Großer ALC", "Arbeitszimmer Regal", Json.map("1", "Hochstrom"));
      Map<String, Object> gbg = Json.obj(gb.get("geraet"));
      pruefe("Großer ALC".equals(Json.str(gbg, "anzeigename")) && Json.str(gbg, "anzeige").startsWith("Großer ALC"),
            "g2 umbenannt: " + Json.str(gbg, "anzeige"));
      try {
         new Api(basis, a[2]).post("geraete/merken", Json.map("geraet", "g1", "merken", "eigen"));
         pruefe(false, "Token darf Geräte nicht merken");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Token darf Geräte nicht merken (403)");
      }

      // Ladelotse
      Map<String, Object> le = api.lotseEinstellungen();
      pruefe(Json.bool(le, "an"), "Lotse an, Zwecke: " + Json.obj(le.get("zwecke")).keySet());
      Map<String, Object> v = api.lotseVorschlag("12", "voll");
      Map<String, Object> vs = Json.obj(v.get("vorschlag"));
      pruefe(!Json.str(vs, "gid").isEmpty(), "Vorschlag Voll machen: " + Json.str(vs, "titel") + " " + Json.str(vs, "programm_name"));
      Map<String, Object> lv = api.lotseVorschlag("12", "leer_voll");
      pruefe(lv.get("vorschlag") != null, "Vorschlag Leer und voll: " + Json.str(Json.obj(lv.get("vorschlag")), "titel"));
      Map<String, Object> pr = api.lotsePruefen("12", "voll", Json.str(vs, "gid"), (int) Json.num(vs, "kanal", 1));
      pruefe(pr.containsKey("spannung_text"), "Prüfen: " + Json.str(pr, "spannung_text") + " ok=" + Json.bool(pr, "ok"));
      try {
         api.post("lotse/start", Json.map("akku", "12", "zweck", "voll", "geraet", Json.str(vs, "gid"), "kanal", 1));
         pruefe(false, "Start ohne Bestätigung abgelehnt");
      } catch (Api.Fehler f) {
         pruefe(f.code == 400, "Start ohne Bestätigung abgelehnt: " + f.getMessage());
      }
      try {
         Map<String, Object> s = api.lotseStart("12", "voll", Json.str(vs, "gid"), (int) Json.num(vs, "kanal", 1), "handys");
         pruefe(true, "Leg los (bestätigt) beantwortet: ok=" + Json.bool(s, "ok") + " " + Json.str(s, "meldung"));
      } catch (Api.Fehler f) {
         // Dienst ohne Bildschirm programmiert nicht → 409 mit Text, was einzustellen ist / headless: 409 with hint
         pruefe(f.code == 409, "Leg los (bestätigt) beantwortet: " + f.code + " " + f.getMessage());
      }
      pruefe(Json.arr(api.lotsePlaene().get("plaene")) != null, "Pläne lesbar");
      pruefe(v.containsKey("aufforderung") && v.containsKey("nicht_verbunden_besser"), "Vorschlag hat Felder für ausgeschaltete Geräte");
      pruefe(v.containsKey("einstellen_hinweis") && !Json.bool(v, "programmiert"), "Dienst: programmiert=false, einstellen_hinweis: "
            + Json.str(v, "einstellen_hinweis"));

      // 0.86: Plan abbrechen / abort a plan
      api.lotseWarten("A0123", "voll", Json.str(vs, "gid"), (int) Json.num(vs, "kanal", 1));
      boolean daP = false;
      for (Object o : Json.arr(api.lotsePlaene().get("plaene"))) daP |= "A0123".equals(Json.str(Json.obj(o), "nummer"));
      pruefe(daP, "wartender Plan (Feld nummer) vorhanden");
      // 0.87: zweiter gleicher Plan → 409 mit Text; Plan mit status_text/kanal_text ohne „g1 K1“
      // 0.87: second identical plan → 409 with text; plan with status_text/kanal_text without "g1 K1"
      try {
         api.lotseWarten("A0123", "voll", Json.str(vs, "gid"), (int) Json.num(vs, "kanal", 1));
         pruefe(false, "zweiter gleicher Plan → 409");
      } catch (Api.Fehler f) {
         pruefe(f.code == 409 && f.getMessage() != null && f.getMessage().length() > 10,
               "zweiter gleicher Plan → 409 (" + f.getMessage() + ")");
      }
      int anzahl = 0;
      for (Object o : Json.arr(api.lotsePlaene().get("plaene"))) {
         Map<String, Object> pl = Json.obj(o);
         if (!"A0123".equals(Json.str(pl, "nummer"))) continue;
         anzahl++;
         String pst = Json.str(pl, "status_text"), kt = Json.str(pl, "kanal_text");
         pruefe(!pst.isEmpty() && !kt.isEmpty() && !kt.matches(".*\\bg\\d+ K\\d+.*") && kt.contains("·"),
               "Plan mit status_text „" + pst + "“ und kanal_text „" + kt + "“");
      }
      pruefe(anzahl == 1, "genau ein Plan für A0123 (" + anzahl + ")");
      Map<String, Object> ab = api.lotseAbbrechen("A0123", true);
      pruefe(Json.bool(ab, "ok") && !Json.bool(ab, "gestoppt"), "wartenden Plan abgebrochen: " + Json.str(ab, "meldung"));
      try {
         api.lotseAbbrechen("A0123", false);
         pruefe(false, "zweites Abbrechen → 404");
      } catch (Api.Fehler f) {
         pruefe(f.code == 404, "zweites Abbrechen → 404 (" + f.getMessage() + ")");
      }

      // 0.86: Kanal stoppen → der Status zeigt es binnen weniger Sekunden (so frischt die App auf)
      // 0.86: stop a channel → the status shows it within seconds (this is what the app refreshes)
      String kg = "g1";
      api.kanal(kg, 1, "start", Json.map("meldung_an", "niemand"));
      boolean lief = warteAufKanal(api, kg, 1, true, 15000);
      pruefe(lief, "Kanal g1 K1 läuft nach Start");
      long t0 = System.currentTimeMillis();
      api.kanal(kg, 1, "stopp", null);
      boolean frei = warteAufKanal(api, kg, 1, false, 8000);
      pruefe(frei, "Kanal frei nach Stopp – im Status nach " + (System.currentTimeMillis() - t0) + " ms");

      // Gastakkus
      Map<String, Object> gt = api.gastTypen();
      Object vid = Json.obj(Json.arr(gt.get("vorlagen")).get(0)).get("id");
      String gnr = api.gastAnlegen(vid, null, null, null, "Nachbar Test", "aus der App", "Kamera-Akku");
      pruefe(gnr.startsWith("G"), "Gastakku angelegt: " + gnr);
      String gnr2 = api.gastAnlegen(null, 4L, 2L, 3.4, "Tobi", "", "Li-Ion-Pack");
      pruefe(gnr2.startsWith("G"), "Gastakku ohne Vorlage angelegt: " + gnr2);
      boolean da = false;
      for (Object o : Json.arr(api.gastListe().get("gaeste"))) da |= gnr.equals(Json.str(Json.obj(o), "nummer"));
      pruefe(da, "Gastakku in der Liste");

      // App 0.88: Akkutyp und Akku anlegen (akkus/auswahl, akkus/typ, akkus/neu), Etikett-Angaben
      // 0.88: create battery type and battery, label info
      pruefe(Json.bool(api.info(), "akku_anlegen"), "info: akku_anlegen = true");
      Map<String, Object> aw = api.akkuAuswahl();
      pruefe(aw != null && Json.bool(aw, "darf_anlegen"), "akkus/auswahl: Verwalter darf anlegen");
      pruefe(!Json.arr(aw.get("typen")).isEmpty() && Json.obj(aw.get("akkutypen")).containsKey("3")
            && !Json.arr(aw.get("bauformen")).isEmpty() && !Json.obj(aw.get("profile")).isEmpty(),
            "akkus/auswahl: Typen " + Json.arr(aw.get("typen")).size() + ", Chemien, Bauformen, Profile");
      String vorNr = Json.str(aw, "naechste_nummer");
      Map<String, Object> awe = Json.obj(aw.get("etikett"));
      pruefe(!vorNr.isEmpty() && java.util.Arrays.asList("fragen", "immer", "nie").contains(Json.str(awe, "frage"))
            && !Json.bool(awe, "moeglich") && !Json.str(awe, "grund").isEmpty(),
            "akkus/auswahl: nächste Nummer " + vorNr + ", Etikett frage=" + Json.str(awe, "frage")
            + ", nicht möglich: " + Json.str(awe, "grund"));
      Map<String, Object> nt = api.akkuTypAnlegen(Json.map("name", "Android-Test AA 088", "akkutyp", 3L, "zellen", 1L,
            "cnenn", 2.1, "hersteller", "Panasonic", "bauform", "AA (Mignon)", "profil", "normal"));
      Map<String, Object> ntt = Json.obj(nt.get("typ"));
      pruefe(Json.bool(nt, "ok") && !Json.str(ntt, "id").isEmpty() && !Json.str(ntt, "kennung").isEmpty(),
            "akkus/typ angelegt: id " + Json.str(ntt, "id") + ", Kennung " + Json.str(ntt, "kennung"));
      try {
         api.akkuTypAnlegen(Json.map("name", "Android-Test AA 088", "akkutyp", 3L, "zellen", 1L, "cnenn", 2.0));
         pruefe(false, "doppelter Typname → 400");
      } catch (Api.Fehler f) {
         pruefe(f.code == 400, "doppelter Typname → 400 (" + f.getMessage() + ")");
      }
      boolean typDa = false;
      for (Object o : Json.arr(api.akkuAuswahl().get("typen"))) typDa |= Json.str(ntt, "id").equals(Json.str(Json.obj(o), "id"));
      pruefe(typDa, "neuer Typ steht in akkus/auswahl");
      Map<String, Object> na = api.akkuNeu(Json.map("vorlage_id", Long.parseLong(Json.str(ntt, "id")),
            "bezeichnung", "aus der App", "herkunft", "Test"));
      String neuNr = Json.str(na, "nummer");
      Map<String, Object> nae = Json.obj(na.get("etikett"));
      pruefe(Json.bool(na, "ok") && neuNr.equals(vorNr) && "Android-Test AA 088".equals(Json.str(na, "vorlage")),
            "akkus/neu ohne Nummer → niedrigste freie " + neuNr + ": " + Json.str(na, "meldung"));
      pruefe(!Json.str(nae, "frage").isEmpty() && !Json.bool(nae, "moeglich") && !Json.str(nae, "grund").isEmpty(),
            "akkus/neu: etikett frage=" + Json.str(nae, "frage") + " moeglich=false ungerade=" + Json.str(nae, "ungerade"));
      try {
         api.akkuNeu(Json.map("vorlage_id", Long.parseLong(Json.str(ntt, "id")), "nummer", neuNr));
         pruefe(false, "doppelte Nummer → 400");
      } catch (Api.Fehler f) {
         pruefe(f.code == 400 && f.getMessage() != null && f.getMessage().contains(neuNr),
               "doppelte Nummer → 400 (" + f.getMessage() + ")");
      }
      try {
         api.akkuNeu(Json.map("vorlage_id", Long.parseLong(Json.str(ntt, "id")), "nummer", "X88B", "kaufdatum", "26.12.2026"));
         pruefe(false, "falsches Kaufdatum → 400");
      } catch (Api.Fehler f) {
         pruefe(f.code == 400, "falsches Kaufdatum → 400 (" + f.getMessage() + ")");
      }
      Map<String, Object> nk = api.akkuNeu(Json.map("vorlage_kennung", Json.str(ntt, "kennung"), "nummer", "X88A",
            "kaufdatum", "2026-12-24", "haendler", "Test", "preis", 3.5));
      pruefe("X88A".equals(Json.str(nk, "nummer")), "akkus/neu über Kennung mit Nummer X88A und Kaufdatum");
      boolean x88 = false;
      for (Object o : api.akkus()) x88 |= "X88A".equals(Json.str(Json.obj(o), "nummer"));
      pruefe(x88, "X88A in der Akkuliste");
      Map<String, Object> sx = api.scan("X88A");
      pruefe("akku".equals(Json.str(sx, "art")), "Suche findet X88A");
      // Token ohne Schalter „akkus“ → 403; Drucken ist im Test aus → 403 (nie echt drucken)
      // token without the "akkus" switch → 403; printing is off in the test → 403 (never print for real)
      Api tokA = new Api(basis, a[2]);
      pruefe(!Json.bool(tokA.akkuAuswahl(), "darf_anlegen"), "Token ohne Schalter: darf_anlegen = false");
      try {
         tokA.akkuTypAnlegen(Json.map("name", "nein", "akkutyp", 3L, "zellen", 1L, "cnenn", 2.0));
         pruefe(false, "Token ohne Schalter: akkus/typ → 403");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403 && f.getMessage().length() > 10, "Token ohne Schalter: akkus/typ → 403 (" + f.getMessage() + ")");
      }
      try {
         tokA.akkuNeu(Json.map("vorlage_id", Long.parseLong(Json.str(ntt, "id"))));
         pruefe(false, "Token ohne Schalter: akkus/neu → 403");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Token ohne Schalter: akkus/neu → 403");
      }
      try {
         api.drucker();
         pruefe(false, "Drucken aus: drucker → 403");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Drucken aus: drucker → 403 (" + f.getMessage() + ")");
      }
      try {
         api.etikettDrucken(java.util.Collections.singletonList(neuNr), "", "doppelt");
         pruefe(false, "Drucken aus: etikett → 403");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Drucken aus: etikett → 403");
      }

      // Meldungen je Handy / notifications per phone
      String hid = "android-test-1";
      Map<String, Object> gs = api.geraetSetzen(hid, "Testhandy", Json.map("fertig", true, "fehler", false,
            "warnung", false, "lotse", false, "erinnerung", false, "system", false), "");
      pruefe(Json.bool(gs, "ok"), "Handy beim Dienst registriert");
      MeldungsEingang.Ergebnis r0 = MeldungsEingang.abholen(api, -1, hid, x -> true);
      pruefe(r0.zeigen.isEmpty(), "erstes Abholen merkt nur den Stand (seit=" + r0.seit + ")");
      long seit = r0.seit;
      int fertig = 0, andere = 0;
      long ende = System.currentTimeMillis() + 115000;
      while (System.currentTimeMillis() < ende && fertig == 0) {
         Thread.sleep(5000);
         MeldungsEingang.Ergebnis r = MeldungsEingang.abholen(api, seit, hid, x -> true);
         seit = r.seit;
         for (Map<String, Object> m : r.zeigen) {
            if ("fertig".equals(Json.str(m, "art"))) fertig++; else andere++;
         }
      }
      pruefe(fertig > 0 && andere == 0, "nur „fertig“ kommt an (Handy-Filter beim Dienst): fertig=" + fertig + " andere=" + andere);
      // ohne Geräte-ID alle Arten, lokaler Filter greift / without device id all kinds, local filter applies
      MeldungsEingang.Ergebnis alle = MeldungsEingang.abholen(api, 0, "", x -> !x.equals("fehler"));
      boolean ohneFehler = true;
      for (Map<String, Object> m : alle.zeigen) ohneFehler &= !"fehler".equals(Json.str(m, "art"));
      pruefe(alle.neu.size() >= alle.zeigen.size() && ohneFehler, "lokaler Arten-Filter: " + alle.zeigen.size() + " von " + alle.neu.size());
      // 0.86: Long-Poll – Antwort erst nach der Wartezeit (oder früher mit Meldung) / long poll
      long lt0 = System.currentTimeMillis();
      Map<String, Object> lp = api.meldungen(seit, hid, 3);
      long dauer = System.currentTimeMillis() - lt0;
      pruefe(dauer >= 2500 || !Json.arr(lp.get("meldungen")).isEmpty(), "Long-Poll wartet (" + dauer + " ms)");
      pruefe(Json.bool(api.geraetEntfernen(hid), "ok"), "Handy abgemeldet");

      // 0.86: Koppeln per Code – Code als Benutzer holen, die erste (nicht erreichbare) Adresse wird übersprungen
      // 0.86: pairing by code – get a code as user; the first (unreachable) address is skipped
      Map<String, Object> kc = Json.obj(api.post("ich/kopplung", Json.map()));
      Kopplung echt = Kopplung.zerlegen(Json.str(kc, "inhalt"));
      pruefe(echt != null && echt.port == Integer.parseInt(basis.replaceAll(".*:", "")) && !Json.str(kc, "inhalt").contains(a[2]),
            "Kopplungscode vom Dienst: " + Json.str(kc, "inhalt"));
      Kopplung k = Kopplung.zerlegen("AWV1:192.0.2.1,127.0.0.1:" + echt.port + ":" + echt.code);
      long kt0 = System.currentTimeMillis();
      Kopplung.Ergebnis ke = k.einloesen("Android-Test (Code)", 1500);
      pruefe("benutzer".equals(ke.modus) && "mathias".equals(ke.benutzer) && ke.basis.contains("127.0.0.1"),
            "Code eingelöst über " + ke.adresse + " (" + (System.currentTimeMillis() - kt0) + " ms): " + ke.meldung);
      Api gekoppelt = new Api(ke.basis, ke.schluessel);
      pruefe("mathias".equals(Json.str(gekoppelt.ich(), "name")), "gekoppeltes Handy ist angemeldet");
      try {
         k.einloesen("nochmal", 1500);
         pruefe(false, "Code nur einmal einlösbar");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Code nur einmal einlösbar (" + f.code + " " + f.getMessage() + ")");
      }
      String sid = "";
      for (Object o : Json.arr(Json.obj(api.get("benutzer/sitzungen")).get("sitzungen"))) {
         Map<String, Object> x = Json.obj(o);
         if (Json.bool(x, "gekoppelt")) sid = Json.str(x, "id");
      }
      pruefe(!sid.isEmpty(), "gekoppeltes Handy in der Benutzerverwaltung");
      api.post("benutzer/widerrufen", Json.map("id", sid));
      try {
         gekoppelt.ich();
         pruefe(false, "Kopplung widerrufen");
      } catch (Api.Fehler f) {
         pruefe(f.code == 401, "Kopplung widerrufen → 401");
      }

      neu090(basis, api, a[2]);

      // Maschinenzugang per Token / machine access by token
      Api tokApi = new Api(basis, a[2]);
      pruefe(Json.arr(tokApi.status().get("geraete")).size() == 2, "Zugangsschlüssel (Token) funktioniert");
      Api falsch = new Api(basis, "falsch-falsch-falsch");
      try {
         falsch.status();
         pruefe(false, "falscher Schlüssel abgelehnt");
      } catch (Api.Fehler f) {
         pruefe(f.code == 401, "falscher Schlüssel abgelehnt (401)");
      }

      // Betrachter darf nicht steuern / viewer may not control
      Api gast = new Api(basis, "");
      gast.anmelden("gast", "gast-gast-gast", "Gast-Handy");
      try {
         gast.lotseStart("12", "voll", Json.str(vs, "gid"), 1, "profil");
         pruefe(false, "Betrachter darf nicht starten");
      } catch (Api.Fehler f) {
         pruefe(f.code == 403, "Betrachter darf nicht starten (403: " + f.getMessage() + ")");
      }
      api.abmelden();
      try {
         api.ich();
         pruefe(false, "nach Abmelden kein Zugriff");
      } catch (Api.Fehler f) {
         pruefe(f.code == 401, "nach Abmelden kein Zugriff (401)");
      }
      System.out.println(fehler == 0 ? "API OK" : "API: " + fehler + " Fehler");
      System.exit(fehler == 0 ? 0 : 1);
   }
}
