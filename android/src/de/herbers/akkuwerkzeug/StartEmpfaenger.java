// Mathias Akku-Werkzeug – Android-App
// Nach dem Neustart bzw. einer Aktualisierung die gewählte Abholung wieder einrichten (nur wenn eingeschaltet).
// after reboot or app update set up the chosen fetching again (only if switched on).
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Empfänger für Systemstart und App-Aktualisierung. / Receiver for boot and app update. */
public class StartEmpfaenger extends BroadcastReceiver {
   /** Abholung neu einrichten, wenn sie nicht ausgeschaltet ist. / Set up the fetching again if it is not off. */
   @Override
   public void onReceive(Context c, Intent i) {
      if (!Einstellungen.AUS.equals(new Einstellungen(c).hintergrund())) {
         Meldungen.kanaeleAnlegen(c);
         Abholung.einrichten(c);
      }
   }
}
