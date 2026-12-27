// Mathias Akku-Werkzeug – Android-App
// Hilfe aus derselben Quelle wie im Desktop-Programm: die Seite /hilfe des eingetragenen Dienstes in einer WebView.
// Nur die eingetragene Adresse wird geladen; fremde Verweise werden nicht geöffnet. Kein JavaScript nötig.
// help from the same source as the desktop program: the service's /hilfe page in a WebView; only the configured
// address is loaded, foreign links are not opened.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.Activity;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

/** Hilfeseite des Dienstes in einer abgesicherten WebView (kein JavaScript, kein Dateizugriff).
 *  Help page of the service in a locked-down WebView (no JavaScript, no file access). */
public class HilfeActivity extends Activity {
   private WebView web;

   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      Ui.init(this);                                 // 0.90: Textkatalog und Farben / catalogue and colours
      final String basis = new Einstellungen(this).basis();
      web = new WebView(this);
      WebSettings s = web.getSettings();
      s.setJavaScriptEnabled(false);
      s.setAllowFileAccess(false);
      s.setAllowContentAccess(false);
      s.setBuiltInZoomControls(true);
      s.setDisplayZoomControls(false);
      final Uri erlaubt = Uri.parse(basis);
      web.setWebViewClient(new WebViewClient() {
         /** Sicherheitsprüfung: nur Verweise auf denselben Rechner und Port laden, alles andere sperren.
          *  Safety check: only load links to the same host and port, block everything else. */
         @Override
         public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            boolean gleich = erlaubt.getHost() != null && erlaubt.getHost().equals(u.getHost())
                  && erlaubt.getPort() == u.getPort();
            if (!gleich) Toast.makeText(HilfeActivity.this, T.k("app_allgemein.fremde_adresse_wird_nicht"), Toast.LENGTH_SHORT).show();
            return !gleich;
         }
      });
      setContentView(web);
      setTitle(T.k("nav.hilfe"));
      if (basis.isEmpty()) {
         Toast.makeText(this, T.k("app_allgemein.zuerst_adresse_eintragen"), Toast.LENGTH_LONG).show();
         finish();
         return;
      }
      // 0.9.0: Bedienungsanleitung in der App-Sprache (deutsch/englisch), dieselbe Datei wie im Programm
      // 0.9.0: user manual in the app language (German/English), the same file as in the program
      web.loadUrl(basis + (T.deutsch() ? "/hilfe/de" : "/hilfe/en"));
   }

   @Override
   public void onBackPressed() {
      if (web != null && web.canGoBack()) web.goBack();
      else super.onBackPressed();
   }
}
