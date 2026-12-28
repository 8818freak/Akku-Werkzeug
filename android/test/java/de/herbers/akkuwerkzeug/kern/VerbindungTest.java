// Mathias Akku-Werkzeug – Android-App: 0.9.3 Test der Verbindungswege von Api gegen einen kleinen HTTP-Server auf
// 127.0.0.1 (freier Port, nur im Test). Hintergrund: In 0.9.3 rief Api.oeffnen() sich selbst auf
// (StackOverflowError auf dem Pixel), und die JSON-Anfragen bekamen den Pin nicht. Jeder Weg (JSON, Binärdaten,
// Textkatalog) muß hier wirklich eine Antwort liefern.
// 0.9.3 test of Api's connection paths against a small HTTP server on 127.0.0.1 (free port, test only). Background:
// in 0.9.3 Api.oeffnen() called itself (StackOverflowError on the Pixel) and JSON requests did not get the pin.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import com.sun.net.httpserver.HttpServer;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Map;

public class VerbindungTest {
   /** Antwort-Text je Pfad. / answer text per path. */
   static String antwort(String pfad) {
      if (pfad.startsWith("/api/v1/info")) return "{\"app\":\"Test\",\"version\":\"0.9.3\"}";
      if (pfad.startsWith("/texte.json")) return "{\"de\":{}}";
      return "PDF-Probe";
   }

   static void alle() throws Exception {
      HttpServer s = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
      s.createContext("/", x -> {
         byte[] b = antwort(x.getRequestURI().toString()).getBytes(StandardCharsets.UTF_8);
         x.getResponseHeaders().add("Content-Type", x.getRequestURI().getPath().startsWith("/api/v1/info")
               || x.getRequestURI().getPath().startsWith("/texte") ? "application/json" : "application/pdf");
         x.sendResponseHeaders(200, b.length);
         x.getResponseBody().write(b);
         x.close();
      });
      s.start();
      try {
         Api api = new Api("http://127.0.0.1:" + s.getAddress().getPort(), "t");
         api.pin(PinningTest.PIN_CA);             // bei http ohne Wirkung / no effect for http
         api.zeitgrenze(5000);
         try {
            Map<String, Object> i = api.info();
            KernTest.pruefe("0.9.3".equals(Json.str(i, "version")), "Api.info() über oeffnen()");
         } catch (StackOverflowError e) {
            KernTest.pruefe(false, "Api.info(): StackOverflowError (oeffnen ruft sich selbst)");
         }
         try {
            KernTest.pruefe(api.texteJson().contains("\"de\""), "Api.texteJson() über oeffnen()");
         } catch (StackOverflowError e) {
            KernTest.pruefe(false, "Api.texteJson(): StackOverflowError");
         }
         try {
            KernTest.pruefe(new String(api.holeBytes("bericht.pdf", 1000), StandardCharsets.UTF_8).equals("PDF-Probe"),
                  "Api.holeBytes() über oeffnen()");
         } catch (StackOverflowError e) {
            KernTest.pruefe(false, "Api.holeBytes(): StackOverflowError");
         }
      } finally {
         s.stop(0);
      }
   }
}
