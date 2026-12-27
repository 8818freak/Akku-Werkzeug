// Mathias Akku-Werkzeug – Android-App
// Winzige mDNS-Abfrage („akkuwerkzeug.local“ → IPv4) nach RFC 6762 („legacy unicast“: Anfrage von einem freien Port,
// Antwort kommt direkt zurück). Bleibt im lokalen Netz (224.0.0.251, TTL 1) – kein Internet.
// Tiny mDNS query ("akkuwerkzeug.local" → IPv4), RFC 6762 legacy unicast. Stays in the local network.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug.kern;

import java.io.ByteArrayOutputStream;
import java.net.DatagramPacket;
import java.net.InetAddress;
import java.net.MulticastSocket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;

public final class Mdns {
   private Mdns() {}

   /** IPv4-Adresse als Text oder null. / IPv4 address as text or null. */
   public static String aufloesen(String name, int zeitgrenzeMs) {
      try (MulticastSocket s = new MulticastSocket()) {
         s.setTimeToLive(1);                     // nur lokales Netz / local network only
         s.setSoTimeout(400);
         byte[] frage = anfrage(name);
         InetAddress gruppe = InetAddress.getByName("224.0.0.251");
         long ende = System.currentTimeMillis() + zeitgrenzeMs;
         int versuch = 0;
         while (System.currentTimeMillis() < ende) {
            if (versuch++ % 3 == 0) s.send(new DatagramPacket(frage, frage.length, gruppe, 5353));
            byte[] puffer = new byte[1500];
            DatagramPacket p = new DatagramPacket(puffer, puffer.length);
            try {
               s.receive(p);
            } catch (SocketTimeoutException e) {
               continue;
            }
            String ip = antwort(puffer, p.getLength(), name);
            if (ip != null) return ip;
         }
      } catch (Exception e) {
         return null;
      }
      return null;
   }

   /** Baut eine mDNS-Anfrage (DNS-Kopf + eine Frage) für den Namen. / builds an mDNS query (DNS header + one question) for the name. */
   static byte[] anfrage(String name) {
      ByteArrayOutputStream b = new ByteArrayOutputStream();
      b.write(0); b.write(0);                    // ID
      b.write(0); b.write(0);                    // Flags: Standardanfrage / standard query
      b.write(0); b.write(1);                    // eine Frage / one question
      for (int k = 0; k < 6; k++) b.write(0);
      for (String teil : name.split("\\.")) {
         byte[] t = teil.getBytes(StandardCharsets.UTF_8);
         b.write(t.length);
         b.write(t, 0, t.length);
      }
      b.write(0);
      b.write(0); b.write(1);                    // Typ A / type A
      b.write(0x80); b.write(1);                 // Klasse IN mit QU-Bit / class IN, unicast response
      return b.toByteArray();
   }

   static String antwort(byte[] d, int n, String name) {
      try {
         int fragen = ((d[4] & 255) << 8) | (d[5] & 255);
         int antworten = (((d[6] & 255) << 8) | (d[7] & 255)) + (((d[8] & 255) << 8) | (d[9] & 255))
               + (((d[10] & 255) << 8) | (d[11] & 255));
         int[] pos = {12};
         for (int k = 0; k < fragen; k++) { namen(d, pos); pos[0] += 4; }
         for (int k = 0; k < antworten && pos[0] < n; k++) {
            String nm = namen(d, pos);
            int typ = ((d[pos[0]] & 255) << 8) | (d[pos[0] + 1] & 255);
            int klasse = (((d[pos[0] + 2] & 255) << 8) | (d[pos[0] + 3] & 255)) & 0x7fff;
            int laenge = ((d[pos[0] + 8] & 255) << 8) | (d[pos[0] + 9] & 255);
            pos[0] += 10;
            if (typ == 1 && klasse == 1 && laenge == 4 && nm.equalsIgnoreCase(name)) {
               int a = pos[0];
               return (d[a] & 255) + "." + (d[a + 1] & 255) + "." + (d[a + 2] & 255) + "." + (d[a + 3] & 255);
            }
            pos[0] += laenge;
         }
      } catch (RuntimeException e) {
         return null;
      }
      return null;
   }

   /** Liest einen DNS-Namen ab pos, folgt Kompressionszeigern (0xC0) und setzt pos hinter den Namen.
    *  Reads a DNS name at pos, follows compression pointers (0xC0) and moves pos past the name. */
   private static String namen(byte[] d, int[] pos) {
      StringBuilder b = new StringBuilder();
      int p = pos[0];
      boolean gesprungen = false;
      int sprung = 0;
      while (true) {
         int l = d[p] & 255;
         if (l == 0) { p++; break; }
         if ((l & 0xC0) == 0xC0) {
            int ziel = ((l & 0x3F) << 8) | (d[p + 1] & 255);
            if (!gesprungen) pos[0] = p + 2;
            gesprungen = true;
            p = ziel;
            if (++sprung > 20) throw new IllegalStateException("Schleife / loop");
            continue;
         }
         if (b.length() > 0) b.append('.');
         b.append(new String(d, p + 1, l, StandardCharsets.UTF_8));
         p += 1 + l;
      }
      if (!gesprungen) pos[0] = p;
      return b.toString();
   }
}
