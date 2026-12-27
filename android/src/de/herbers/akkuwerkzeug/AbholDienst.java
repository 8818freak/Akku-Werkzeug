// Mathias Akku-Werkzeug – Android-App
// „Schnelle“ Abholung: Vordergrunddienst mit unauffälliger Daueranzeige, holt jede Minute ab. Abschaltbar in der App
// und über die Schaltfläche in der Daueranzeige.
// "fast" fetching: foreground service with an unobtrusive persistent notification, fetches every minute.
// 0.86: kann der Dienst warten (info.meldungen_warten_max_s), hält die App die Anfrage offen (Long-Poll, 50 s) und
// fragt sofort wieder – Meldungen kommen so binnen Sekunden bei weniger Anfragen. Bei Fehlern wie bisher Abstand.
// 0.86: if the service supports waiting, long poll (50 s) and ask again at once; on errors back off as before.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;

/** Vordergrunddienst für die schnelle Abholung der Meldungen; läuft in einem eigenen Faden.
 *  Foreground service for the fast fetching of notifications; runs in its own thread. */
public class AbholDienst extends Service {
   private HandlerThread faden;
   private Handler handler;
   private final Runnable schritt = new Runnable() {
      /** Ein Abholschritt; danach 1 s (Long-Poll ok) oder der eingestellte Abstand bis zum nächsten.
       *  One fetch step; then 1 s (long poll ok) or the configured interval until the next one. */
      @Override
      public void run() {
         int warten = langPoll();
         int n = Meldungen.abholen(getApplicationContext(), warten);
         long pause = (warten > 0 && n >= 0) ? 1000L : new Einstellungen(AbholDienst.this).abstandSchnellS() * 1000L;
         handler.postDelayed(this, pause);
      }
   };

   /** Start: Aktion „aus“ beendet den Dienst; sonst Daueranzeige zeigen und die Abholschleife einmal starten.
    *  Start: the action "aus" stops the service; else show the persistent notification and start the loop once. */
   @Override
   public int onStartCommand(Intent intent, int flags, int startId) {
      if (intent != null && "aus".equals(intent.getAction())) {
         new Einstellungen(this).hintergrund(Einstellungen.AUS);
         stopSelf();
         return START_NOT_STICKY;
      }
      Meldungen.kanaeleAnlegen(this);                 // lädt auch den Textkatalog / also loads the catalogue
      PendingIntent aus = PendingIntent.getService(this, 2, new Intent(this, AbholDienst.class).setAction("aus"),
            PendingIntent.FLAG_IMMUTABLE);
      PendingIntent auf = PendingIntent.getActivity(this, 3, new Intent(this, MainActivity.class),
            PendingIntent.FLAG_IMMUTABLE);
      Notification n = new Notification.Builder(this, Meldungen.KANAL_DIENST)
            .setSmallIcon(R.drawable.ic_meldung)
            .setContentTitle(T.k("app_meldungen.akku_werkzeug_meldungen_werden"))
            .setContentText(new Einstellungen(this).adresse())
            .setContentIntent(auf)
            .addAction(new Notification.Action.Builder(null, T.k("app_meldungen.abholung_beenden"), aus).build())
            .setOngoing(true)
            .build();
      if (android.os.Build.VERSION.SDK_INT >= 34)
         startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
      else
         startForeground(1, n);
      if (faden == null) {
         faden = new HandlerThread("Meldungen-schnell");
         faden.start();
         handler = new Handler(faden.getLooper());
         handler.post(schritt);
      }
      return START_STICKY;
   }

   private int wartenMax = -1;
   private long wartenGeprueft;

   /** Long-Poll-Dauer (0 = Dienst kann es nicht); info wird höchstens alle 10 min gefragt.
    *  long poll duration (0 = not supported); info asked at most every 10 min. */
   private int langPoll() {
      long jetzt = System.currentTimeMillis();
      if (wartenMax < 0 || jetzt - wartenGeprueft > 600000) {
         wartenGeprueft = jetzt;
         try {
            Einstellungen e = new Einstellungen(this);
            if (e.verbunden()) wartenMax = (int) de.herbers.akkuwerkzeug.kern.Json.num(e.api().info(), "meldungen_warten_max_s", 0);
         } catch (Exception x) {
            if (wartenMax < 0) wartenMax = 0;
         }
      }
      return Math.min(50, Math.max(0, wartenMax));
   }

   /** Ende: Faden sauber beenden (laufender Schritt darf fertig werden). / End: quit the thread safely. */
   @Override
   public void onDestroy() {
      if (faden != null) faden.quitSafely();
      faden = null;
      super.onDestroy();
   }

   @Override
   public IBinder onBind(Intent intent) {
      return null;
   }
}
