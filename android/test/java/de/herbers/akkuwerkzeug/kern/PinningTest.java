// Mathias Akku-Werkzeug – Android-App: 0.9.3 Tests für HTTPS-Kopplung (Code mit „;s=…;f=…“) und Zertifikat-Pinning.
// Die Zertifikate unten hat zertifikat.py des Akku-Werkzeugs erzeugt (Laufzeit 100 Jahre, nur für diesen Test).
// 0.9.3 tests for HTTPS pairing (code with ";s=…;f=…") and certificate pinning. The certificates below were created
// by the Akku-Werkzeug's zertifikat.py (valid for 100 years, for this test only).
package de.herbers.akkuwerkzeug.kern;

import java.io.ByteArrayInputStream;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Base64;

public class PinningTest {
   static final String CA = "MIIB6DCCAY6gAwIBAgIQCrcgZUQh3ii5ebvXsDhE0TAKBggqhkjOPQQDAjAhMQ0wCwYDVQQKDARUZXN0MRAwDgYDVQQDDAdUZXN0IENBMCAXDTI2MTIyNzA4MjEwMVoYDzIxMjYxMjAzMDkyMTAxWjAhMQ0wCwYDVQQKDARUZXN0MRAwDgYDVQQDDAdUZXN0IENBMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEvhPVJfMY8Rx0+KtcGaEGwnzbfaB1UhZv5dsy36Vu7HWfrElI8z8+jBORHjH83HA3yT7XpTO9ZjubbePI4N2svaOBpTCBojASBgNVHRMBAf8ECDAGAQH/AgEAMA4GA1UdDwEB/wQEAwIBBjBdBgNVHR4EVjBUoFIwB4IFbG9jYWwwC4IJbG9jYWxob3N0MAqHCAoAAAD/AAAAMAqHCKwQAAD/8AAAMAqHCMCoAAD//wAAMAqHCH8AAAD/AAAAMAqHCKn+AAD//wAAMB0GA1UdDgQWBBRy0KQcO7yNGtwJRcz8bPeYjYOWNTAKBggqhkjOPQQDAgNIADBFAiEA6345fdg+8v3mYPsSnV1d+xICKyvMEmmdFROSxFbtC4oCIGAun+OgRF3+PJvhBE0qTGCZccaorLwL2lvGwUzHumya";
   static final String CA2 = "MIIB7DCCAZKgAwIBAgIQZqsoKs0xfn1aarsNWtwyMTAKBggqhkjOPQQDAjAjMQ0wCwYDVQQKDARUZXN0MRIwEAYDVQQDDAlBbmRlcmUgQ0EwIBcNMjYxMjI3MDgyMTAxWhgPMjEyNjEyMDMwOTIxMDFaMCMxDTALBgNVBAoMBFRlc3QxEjAQBgNVBAMMCUFuZGVyZSBDQTBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABMn8S+MHcUAkJZmxaQrSHVnOAv0A0vZmOuwTNE2igZPVPur0hQvLLRJNP/lRA1kakrY+uqCQ4zVj9+/CLrkkdRSjgaUwgaIwEgYDVR0TAQH/BAgwBgEB/wIBADAOBgNVHQ8BAf8EBAMCAQYwXQYDVR0eBFYwVKBSMAeCBWxvY2FsMAuCCWxvY2FsaG9zdDAKhwgKAAAA/wAAADAKhwisEAAA//AAADAKhwjAqAAA//8AADAKhwh/AAAA/wAAADAKhwip/gAA//8AADAdBgNVHQ4EFgQUi4u4Hn7iqJTxfRaemnirOrakYlYwCgYIKoZIzj0EAwIDSAAwRQIhAIJqlTOizsrzt77IKN7rYEIAun/RxNTgxFWkHmKXyrz1AiBmGrbR1cRz46s9SGFl3+rEqEFVnUX/Pe+cy1heNMrWFA==";
   static final String SRV = "MIIB0DCCAXWgAwIBAgIQNaBwn4f5ruG+6/amTug0RzAKBggqhkjOPQQDAjAhMQ0wCwYDVQQKDARUZXN0MRAwDgYDVQQDDAdUZXN0IENBMCAXDTI2MTIyNzA4MjEwMVoYDzIxMjYxMjAzMDkyMTAxWjAdMQ0wCwYDVQQKDARUZXN0MQwwCgYDVQQDDANzcnYwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAASo2sxpPGZZP8+ODK74VOmZ88A2u1emMFT8F3wqcPX2ygWskcnAddsSTYArVqqgHRTEKjb34MrTT2d9GPI1qAmso4GQMIGNMAwGA1UdEwEB/wQCMAAwDgYDVR0PAQH/BAQDAgeAMBMGA1UdJQQMMAoGCCsGAQUFBwMBMBgGA1UdEQQRMA+CB3gubG9jYWyHBMCoAQUwHwYDVR0jBBgwFoAUctCkHDu8jRrcCUXM/Gz3mI2DljUwHQYDVR0OBBYEFJ13jxh420nqXu3EKoKsRLjkdg1zMAoGCCqGSM49BAMCA0kAMEYCIQD4Ei6U+HbD7GEDVS/LxCPmAxVon8hMd9yGSMbBaXo7oQIhANOiJdZeZH34g/eVF102+2vG4MvMGKiwshIjmSx+r9d/";
   static final String SRV2 = "MIIB0DCCAXegAwIBAgIQUnMtOWxs5F5zaIYFQe56oTAKBggqhkjOPQQDAjAjMQ0wCwYDVQQKDARUZXN0MRIwEAYDVQQDDAlBbmRlcmUgQ0EwIBcNMjYxMjI3MDgyMTAxWhgPMjEyNjEyMDMwOTIxMDFaMB0xDTALBgNVBAoMBFRlc3QxDDAKBgNVBAMMA3NydjBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABKjazGk8Zlk/z44MrvhU6ZnzwDa7V6YwVPwXfCpw9fbKBayRycB12xJNgCtWqqAdFMQqNvfgytNPZ30Y8jWoCayjgZAwgY0wDAYDVR0TAQH/BAIwADAOBgNVHQ8BAf8EBAMCB4AwEwYDVR0lBAwwCgYIKwYBBQUHAwEwGAYDVR0RBBEwD4IHeC5sb2NhbIcEwKgBBTAfBgNVHSMEGDAWgBSLi7gefuKolPF9Fp6aeKs6tqRiVjAdBgNVHQ4EFgQUnXePGHjbSepe7cQqgqxEuOR2DXMwCgYIKoZIzj0EAwIDRwAwRAIgN9AL+M/iNJtqcNLL5EQnZycZd/EvBmciT087RaPvUNACIA4xd1eraCO4Xkixo0F3lH2bHm02AqF1F838+PIPfyur";
   static final String PIN_CA = "_rpSedEylNiiIs7DHPAavgRvlSBBkYSdPTlNCGuY_is";

   /** Zertifikat aus base64-DER. / certificate from base64 DER. */
   static X509Certificate zert(String b64) throws Exception {
      return (X509Certificate) CertificateFactory.getInstance("X.509")
            .generateCertificate(new ByteArrayInputStream(Base64.getDecoder().decode(b64)));
   }

   /** true, wenn der Prüfer die Kette annimmt. / true if the checker accepts the chain. */
   static boolean nimmt(String pin, X509Certificate... kette) {
      try {
         new Pinning.Pruefer(pin).checkServerTrusted(kette, "ECDHE_ECDSA");
         return true;
      } catch (CertificateException e) {
         return false;
      }
   }

   static void alle() throws Exception {
      // Kopplungscode mit HTTPS-Zusatz / pairing code with HTTPS suffix
      Kopplung k = Kopplung.zerlegen("AWV1:192.168.1.5,rechner.local:8657:K5ZDQ3GHKQ;s=8658;f=" + PIN_CA);
      KernTest.pruefe(k != null && k.code.equals("K5ZDQ3GHKQ") && k.port == 8657 && k.httpsPort == 8658
            && k.pin.equals(PIN_CA), "Kopplung mit HTTPS zerlegen");
      KernTest.pruefe(k != null && k.basen().get(0).equals("https://192.168.1.5:8658"), "Kopplung https-Basis");
      Kopplung alt = Kopplung.zerlegen("AWV1:192.168.1.5:8657:K5ZDQ3GHKQ");
      KernTest.pruefe(alt != null && alt.httpsPort == 0 && alt.pin.isEmpty() && alt.schema().equals("http"),
            "alter Code ohne Zusatz bleibt http");
      Kopplung kaputt = Kopplung.zerlegen("AWV1:192.168.1.5:8657:K5ZDQ3GHKQ;s=8658;f=zukurz");
      KernTest.pruefe(kaputt != null && kaputt.httpsPort == 0, "ungültiger Pin → kein https");
      KernTest.pruefe(Kopplung.zerlegen("AWV1:192.168.1.5:8657:K5ZDQ3GHKQ;s=99999;f=" + PIN_CA) == null,
            "https-Port ungültig");
      KernTest.pruefe(Kopplung.zerlegen("AWV1:192.168.1.5:8657:;s=8658;f=" + PIN_CA) == null, "Code fehlt");
      // Pinning
      X509Certificate ca = zert(CA), ca2 = zert(CA2), srv = zert(SRV), srv2 = zert(SRV2);
      KernTest.pruefe(PIN_CA.equals(Pinning.pinAus(ca)), "Pin wie in Python (" + Pinning.pinAus(ca) + ")");
      KernTest.pruefe(Pinning.gueltig(PIN_CA) && !Pinning.gueltig("abc") && !Pinning.gueltig(null), "Pin gültig");
      KernTest.pruefe(Pinning.fingerabdruck(PIN_CA).length() == 95 && Pinning.fingerabdruck(PIN_CA).startsWith("FE:BA:"),
            "Fingerabdruck " + Pinning.fingerabdruck(PIN_CA));
      KernTest.pruefe(nimmt(PIN_CA, srv, ca), "Kette Server + gepinnte CA angenommen");
      KernTest.pruefe(!nimmt(PIN_CA, srv), "nur Serverzertifikat abgelehnt");
      KernTest.pruefe(!nimmt(PIN_CA, srv, ca2), "fremde CA abgelehnt");
      KernTest.pruefe(!nimmt(PIN_CA, srv2, ca), "Server von anderer CA signiert abgelehnt");
   }
}
