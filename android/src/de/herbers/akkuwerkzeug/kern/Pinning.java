// Mathias Akku-Werkzeug – Android-App
// 0.9.3: HTTPS mit dem eigenen Zertifikat des Akku-Werkzeugs – Zertifikat-Pinning statt Systemvertrauen.
// Beim Koppeln per Code (AWV1 …;s=<port>;f=<pin>) kennt die App den SHA-256-Fingerabdruck der eigenen
// Zertifizierungsstelle (CA) des Rechners. Bei jeder https-Verbindung prüft sie: In der Kette, die der Rechner schickt,
// steht genau diese CA (Fingerabdruck gleich), das Serverzertifikat ist von ihr signiert und beide sind gültig.
// Der Hostname wird dabei nicht verglichen: Die CA gehört nur diesem Rechner (und darf nur .local/localhost/private
// Adressen signieren), und so klappt es auch nach einem Adreßwechsel, bevor der Rechner das Zertifikat erneuert.
// Ohne Pin (https-Adresse von Hand eingetragen) gilt das normale Android-Vertrauen inkl. vom Nutzer installierter
// CA-Zertifikate (res/xml/netzsicherheit.xml).
// 0.9.3: HTTPS with the Akku-Werkzeug's own certificate – certificate pinning instead of system trust. When pairing by
// code the app learns the SHA-256 fingerprint of the computer's own CA. On every https connection it checks: exactly
// this CA is in the chain, the server certificate is signed by it, both are valid. The host name is not compared (the
// CA belongs to this computer only and may sign only .local/localhost/private addresses; this also survives an address
// change). Without a pin (https address typed in) normal Android trust incl. user-installed CAs applies.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Base64;

import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

public final class Pinning {
   private Pinning() { }

   /** Ein Pin ist base64url (ohne „=“) eines SHA-256 – 43 Zeichen. / a pin is base64url of a SHA-256 – 43 chars. */
   public static boolean gueltig(String pin) {
      return pin != null && pin.matches("[A-Za-z0-9_-]{43}");
   }

   /** Pin eines Zertifikats (SHA-256 der DER-Form, base64url). / pin of a certificate (SHA-256 of DER, base64url). */
   public static String pinAus(X509Certificate c) throws CertificateException {
      try {
         byte[] h = MessageDigest.getInstance("SHA-256").digest(c.getEncoded());
         return Base64.getUrlEncoder().withoutPadding().encodeToString(h);
      } catch (java.security.NoSuchAlgorithmException e) {
         throw new CertificateException(e);
      }
   }

   /** Fingerabdruck zum Anzeigen „AB:CD:…“ aus dem Pin. / display fingerprint "AB:CD:…" from the pin. */
   public static String fingerabdruck(String pin) {
      if (!gueltig(pin)) return "";
      byte[] b = Base64.getUrlDecoder().decode(pin);
      StringBuilder s = new StringBuilder();
      for (int i = 0; i < b.length; i++) {
         if (i > 0) s.append(':');
         s.append(String.format("%02X", b[i] & 0xff));
      }
      return s.toString();
   }

   /** Vertrauensprüfung für genau eine CA. / trust check for exactly one CA. */
   public static final class Pruefer implements X509TrustManager {
      private final String pin;

      public Pruefer(String pin) { this.pin = pin; }

      @Override public void checkClientTrusted(X509Certificate[] kette, String art) throws CertificateException {
         throw new CertificateException("nicht vorgesehen / not supported");
      }

      @Override public void checkServerTrusted(X509Certificate[] kette, String art) throws CertificateException {
         if (kette == null || kette.length == 0) throw new CertificateException("Keine Zertifikatskette / no chain");
         X509Certificate server = kette[0];
         for (int i = 1; i < kette.length; i++) {
            X509Certificate ca = kette[i];
            if (!pin.equals(pinAus(ca))) continue;
            try {
               server.verify(ca.getPublicKey());
            } catch (Exception e) {
               throw new CertificateException("Serverzertifikat nicht von der gekoppelten CA / server certificate not "
                     + "signed by the paired CA");
            }
            ca.checkValidity();
            server.checkValidity();
            return;
         }
         throw new CertificateException("Fingerabdruck des Zertifikats stimmt nicht – bitte neu koppeln / certificate "
               + "fingerprint does not match – please pair again");
      }

      @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
   }

   /** Socket-Fabrik, die nur die gekoppelte CA annimmt. / socket factory accepting only the paired CA. */
   public static SSLSocketFactory fabrik(String pin) {
      try {
         SSLContext k = SSLContext.getInstance("TLS");
         k.init(null, new TrustManager[]{new Pruefer(pin)}, new SecureRandom());
         return k.getSocketFactory();
      } catch (java.security.GeneralSecurityException e) {
         throw new IllegalStateException(e);
      }
   }

   /** Hostname nicht vergleichen (siehe oben) – nur zusammen mit fabrik(pin)! / skip host name check, only with pin. */
   public static final HostnameVerifier OHNE_NAMENSVERGLEICH = (name, sitzung) -> true;

   /** Verbindung mit Pin versehen (nichts bei http oder leerem Pin). / apply the pin (nothing for http or no pin). */
   public static void anwenden(java.net.URLConnection c, String pin) {
      if (!(c instanceof HttpsURLConnection) || !gueltig(pin)) return;
      HttpsURLConnection h = (HttpsURLConnection) c;
      h.setSSLSocketFactory(fabrik(pin));
      h.setHostnameVerifier(OHNE_NAMENSVERGLEICH);
   }
}
