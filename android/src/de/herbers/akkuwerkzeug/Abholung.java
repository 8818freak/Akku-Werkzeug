// Mathias Akku-Werkzeug – Android-App
// Hintergrund-Abholung der Meldungen, ab Werk AUS. „Sparsam“: Android-Aufgabe (JobScheduler) etwa alle 15 min, nur im
// WLAN/ungemessenen Netz – schont den Akku. „Schnell“: Vordergrunddienst mit Daueranzeige, Abstand 1 min.
// background fetching, off by default. "economical": JobScheduler ~15 min, unmetered network only. "fast":
// foreground service with persistent notification, 1 min interval.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;

/** Android-Aufgabe für die sparsame Abholung; richtet auch den schnellen Dienst ein oder ab.
 *  JobScheduler job for the economical mode; also starts or stops the fast foreground service. */
public class Abholung extends JobService {
   static final int AUFGABE = 4711;

   /** Richtet die gewählte Abholart ein bzw. schaltet alles ab (auch ohne Verbindung).
    *  Sets up the chosen mode or switches everything off (also when not connected). */
   public static void einrichten(Context c) {
      Einstellungen e = new Einstellungen(c);
      JobScheduler js = c.getSystemService(JobScheduler.class);
      String h = e.verbunden() ? e.hintergrund() : Einstellungen.AUS;
      if (Einstellungen.SPARSAM.equals(h)) {
         js.schedule(new JobInfo.Builder(AUFGABE, new ComponentName(c, Abholung.class))
               .setPeriodic(15 * 60 * 1000L)
               .setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED)
               .setPersisted(true)
               .build());
      } else {
         js.cancel(AUFGABE);
      }
      Intent d = new Intent(c, AbholDienst.class);
      if (Einstellungen.SCHNELL.equals(h)) c.startForegroundService(d);
      else c.stopService(d);
   }

   /** Holt die Meldungen in einem eigenen Faden (kein Netz im Hauptfaden); true = Arbeit läuft noch.
    *  Fetches the messages on a separate thread (no network on the main thread); true = work still running. */
   @Override
   public boolean onStartJob(JobParameters p) {
      new Thread(() -> {
         Meldungen.abholen(getApplicationContext());
         jobFinished(p, false);
      }, "Meldungen-Abholung").start();
      return true;
   }

   @Override
   public boolean onStopJob(JobParameters p) {
      return true;
   }
}
