// Mathias Akku-Werkzeug – Android-App
// Meldungen des Akku-Werkzeugs abholen (GET /api/v1/meldungen?seit=&geraet=) und als Android-Benachrichtigung zeigen.
// Je Meldungsart ein eigener Benachrichtigungskanal (im System einzeln abschaltbar) plus Auswahl in der App, die
// auch beim Dienst als Einstellung dieses Handys hinterlegt wird (POST /api/v1/ich/geraet). Kein Push, kein Internet.
// fetch notifications from the tool and show them as Android notifications; one channel per kind, per-phone choice
// stored at the service too. No push, no internet.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import de.herbers.akkuwerkzeug.kern.Api;
import de.herbers.akkuwerkzeug.kern.Json;
import de.herbers.akkuwerkzeug.kern.MeldungsEingang;

/** Holt die Meldungen vom Akku-Werkzeug ab und zeigt sie als Android-Benachrichtigungen.
 *  Fetches the messages from the desktop service and shows them as Android notifications. */
public final class Meldungen {
   private Meldungen() {}

   public static final String KANAL_STILL = "still";
   public static final String KANAL_DIENST = "dienst";
   private static final java.util.concurrent.locks.ReentrantLock SPERRE = new java.util.concurrent.locks.ReentrantLock();

   /** Legt die Benachrichtigungskanäle an (je Meldungsart einer, mehrfach aufrufbar).
    *  Creates the notification channels (one per message kind; safe to call repeatedly). */
   public static void kanaeleAnlegen(Context c) {
      T.init(c);
      NotificationManager nm = c.getSystemService(NotificationManager.class);
      for (String art : Einstellungen.ARTEN) {
         int wichtig = art.equals("fehler") || art.equals("warnung") ? NotificationManager.IMPORTANCE_HIGH
               : NotificationManager.IMPORTANCE_DEFAULT;
         NotificationChannel k = new NotificationChannel("art_" + art, Einstellungen.artName(art), wichtig);
         k.setDescription(T.k("app_meldungen.meldungen_art_vom_akku",
               "art", Einstellungen.artName(art)));
         nm.createNotificationChannel(k);
      }
      NotificationChannel s = new NotificationChannel(KANAL_STILL, T.k("app_meldungen.meldungen_ruhezeit_ohne_ton"), NotificationManager.IMPORTANCE_LOW);
      nm.createNotificationChannel(s);
      NotificationChannel d = new NotificationChannel(KANAL_DIENST, T.k("app_meldungen.abholung_hintergrund_daueranzeige"), NotificationManager.IMPORTANCE_MIN);
      d.setShowBadge(false);
      nm.createNotificationChannel(d);
   }

   /**
    * Einmal abholen und neue Meldungen anzeigen. Beim allerersten Abholen wird nur der Stand gemerkt (keine Flut alter
    * Meldungen). Liefert die Anzahl neu gezeigter Meldungen oder -1 bei Fehler.
    * fetch once and show new notifications; on the very first fetch only remember the position. Returns count or -1.
    */
   public static int abholen(Context c) {
      return abholen(c, 0);
   }

   /** 0.86: wartenS &gt; 0 = Long-Poll (nur im eigenen Faden, z. B. im Vordergrunddienst „Schnell“).
    *  wartenS &gt; 0 = long poll (only in its own thread, e.g. the "fast" foreground service). */
   public static int abholen(Context c, int wartenS) {
      // 0.86: wartet gerade ein Long-Poll, kehrt ein kurzer Aufruf (z. B. aus dem Fenster) sofort zurück, statt
      // einen Netzfaden bis zu 50 s zu blockieren. / if a long poll is waiting, a short call returns at once.
      if (wartenS <= 0) {
         if (!SPERRE.tryLock()) return 0;
      } else {
         SPERRE.lock();
      }
      try {
         T.init(c);
         Einstellungen e = new Einstellungen(c);
         if (!e.verbunden()) return -1;
         Api api = e.api();
         api.zeitgrenze(6000);
         try {
            boolean benutzer = "benutzer".equals(e.modus());
            MeldungsEingang.Ergebnis r = MeldungsEingang.abholen(api, e.seit(), benutzer ? e.geraeteId() : "", e::art,
                  wartenS);
            for (Map<String, Object> x : r.neu) merken(e, x);
            boolean ruhe = ruheJetzt(e.ruhe());
            for (Map<String, Object> x : r.zeigen) zeigen(c, x, Json.bool(x, "still") || ruhe);
            e.seit(r.seit);
            return r.zeigen.size();
         } catch (Exception ex) {
            return -1;
         }
      } finally {
         SPERRE.unlock();
      }
   }

   /** Ruhezeit „22:00-07:00“ (auch über Mitternacht) auf dem Handy. / quiet time on the phone. */
   static boolean ruheJetzt(String ruhe) {
      if (ruhe == null || !ruhe.contains("-")) return false;
      try {
         String[] t = ruhe.split("-", 2);
         int a = minuten(t[0]), b = minuten(t[1]);
         java.util.Calendar k = java.util.Calendar.getInstance();
         int jetzt = k.get(java.util.Calendar.HOUR_OF_DAY) * 60 + k.get(java.util.Calendar.MINUTE);
         return a <= b ? (jetzt >= a && jetzt < b) : (jetzt >= a || jetzt < b);
      } catch (RuntimeException x) {
         return false;
      }
   }

   /** Wandelt „HH:MM“ in Minuten seit Mitternacht. / converts "HH:MM" to minutes since midnight. */
   static int minuten(String s) {
      String[] t = s.trim().split(":");
      return Integer.parseInt(t[0].trim()) * 60 + Integer.parseInt(t[1].trim());
   }

   /** Legt die Meldung vorn in die Liste der letzten Meldungen (höchstens 60).
    *  Puts the message at the front of the recent-messages list (at most 60). */
   private static void merken(Einstellungen e, Map<String, Object> x) {
      List<Object> l;
      try {
         l = Json.arr(Json.lesen(e.letzteMeldungen()));
      } catch (RuntimeException ex) {
         l = new ArrayList<>();
      }
      l.add(0, x);
      while (l.size() > 60) l.remove(l.size() - 1);
      e.letzteMeldungen(Json.schreiben(l));
   }

   static void zeigen(Context c, Map<String, Object> x, boolean still) {
      String art = Json.str(x, "art");
      // 0.90: Texte kommen in der Sprache der App (lang=) vom Dienst / texts come in the app's language
      String titel = Json.str(x, "art_text");
      if (titel.isEmpty()) titel = Einstellungen.artName(art);
      StringBuilder text = new StringBuilder(Json.str(x, "text"));
      String akku = Json.str(x, "akku");
      if (!akku.isEmpty() && text.indexOf(akku) < 0) text.append(T.k("meldungstext.akku", "nummer", akku));
      Intent auf = new Intent(c, MainActivity.class).putExtra("reiter", "meldungen")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
      PendingIntent pi = PendingIntent.getActivity(c, 1, auf, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
      Notification n = new Notification.Builder(c, still ? KANAL_STILL : "art_" + art)
            .setSmallIcon(R.drawable.ic_meldung)
            .setContentTitle(titel)
            .setContentText(text)
            .setStyle(new Notification.BigTextStyle().bigText(text))
            .setContentIntent(pi)
            .setAutoCancel(true)
            .setCategory(art.equals("fehler") ? Notification.CATEGORY_ERROR : Notification.CATEGORY_STATUS)
            .build();
      int id = 1000 + (int) (Json.num(x, "id", 0) % 100000);
      c.getSystemService(NotificationManager.class).notify(id, n);
   }

   /** Auswahl dieses Handys beim Dienst hinterlegen (nur mit Benutzeranmeldung). / store this phone's choice. */
   public static void geraetMelden(Context c) throws java.io.IOException {
      Einstellungen e = new Einstellungen(c);
      if (!e.verbunden() || !"benutzer".equals(e.modus())) return;
      Map<String, Object> arten = Json.map();
      for (String a : Einstellungen.ARTEN) arten.put(a, e.art(a));
      e.api().geraetSetzen(e.geraeteId(), android.os.Build.MODEL, arten, e.ruhe());
   }
}
