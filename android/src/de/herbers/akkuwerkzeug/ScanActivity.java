// Mathias Akku-Werkzeug – Android-App
// Kamera-Scan der Akku-Etiketten (DataMatrix „AW:<Nr>“) mit dem eigenen Dekoder – ohne ML Kit, ohne Google.
// Nutzt die einfache Kamera-Schnittstelle (android.hardware.Camera, auf allen Geräten vorhanden) mit Vorschaubild;
// jedes Bild wird im Hintergrund durchsucht, bis ein Code gelesen ist. Taschenlampe zuschaltbar.
// camera scan of battery labels with our own decoder – no ML Kit, no Google. Uses android.hardware.Camera preview
// frames, decoded in the background until a code is read. Torch optional.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.Gravity;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import de.herbers.akkuwerkzeug.kern.DataMatrixSucher;

// Scan-Bildschirm: Vorschau, Zielrahmen, Licht- und Abbrechen-Knopf; liefert den gelesenen Text als Extra „text“.
// Die alte Camera-Schnittstelle ist veraltet, aber überall vorhanden – daher die Warnung unterdrückt.
// scan screen: preview, aiming frame, torch and cancel button; returns the decoded text as extra "text".
// The old Camera API is deprecated but available everywhere – hence the warning is suppressed.
@SuppressWarnings("deprecation")
public class ScanActivity extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
   private Camera kamera;
   private SurfaceView flaeche;
   private int breite, hoehe;
   private volatile boolean beschaeftigt, fertig, licht;
   private final ExecutorService arbeiter = Executors.newSingleThreadExecutor();
   private TextView hinweis;

   @Override
   protected void onCreate(Bundle b) {
      super.onCreate(b);
      Ui.init(this);                                 // 0.90: Textkatalog und Farben / catalogue and colours
      FrameLayout rahmen = new FrameLayout(this);
      flaeche = new SurfaceView(this);
      rahmen.addView(flaeche);
      View ziel = new View(this);                  // Zielrahmen in der Mitte / aiming frame
      android.graphics.drawable.GradientDrawable g = new android.graphics.drawable.GradientDrawable();
      g.setStroke(Ui.dp(this, 3), Color.argb(200, 255, 200, 0));
      g.setCornerRadius(Ui.dp(this, 12));
      ziel.setBackground(g);
      int s = Ui.dp(this, 220);
      rahmen.addView(ziel, new FrameLayout.LayoutParams(s, s, Gravity.CENTER));
      LinearLayout unten = new LinearLayout(this);
      unten.setOrientation(LinearLayout.VERTICAL);
      unten.setBackgroundColor(Color.argb(160, 0, 0, 0));
      int pad = Ui.dp(this, 12);
      unten.setPadding(pad, pad, pad, pad);
      hinweis = new TextView(this);
      hinweis.setTextColor(Color.WHITE);
      hinweis.setTextSize(16);
      hinweis.setText(T.k("app_scan.etikett_datamatrix_code_rahmen"));
      unten.addView(hinweis);
      LinearLayout knoepfe = new LinearLayout(this);
      Button lampe = new Button(this);
      lampe.setText(T.k("app_scan.licht"));
      lampe.setOnClickListener(v -> lichtUmschalten());
      Button ende = new Button(this);
      ende.setText(T.k("knopf.abbrechen"));
      ende.setOnClickListener(v -> { setResult(RESULT_CANCELED); finish(); });
      knoepfe.addView(lampe, new LinearLayout.LayoutParams(0, -2, 1));
      knoepfe.addView(ende, new LinearLayout.LayoutParams(0, -2, 1));
      unten.addView(knoepfe);
      rahmen.addView(unten, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
      setContentView(rahmen);
      flaeche.getHolder().addCallback(this);
   }

   // Taschenlampe an/aus, nur wenn die Kamera den Dauerlicht-Modus kann.
   // torch on/off, only if the camera supports the torch mode.
   private void lichtUmschalten() {
      if (kamera == null) return;
      try {
         Camera.Parameters p = kamera.getParameters();
         List<String> arten = p.getSupportedFlashModes();
         if (arten == null || !arten.contains(Camera.Parameters.FLASH_MODE_TORCH)) return;
         licht = !licht;
         p.setFlashMode(licht ? Camera.Parameters.FLASH_MODE_TORCH : Camera.Parameters.FLASH_MODE_OFF);
         kamera.setParameters(p);
      } catch (RuntimeException e) { /* Lampe nicht verfügbar / torch not available */ }
   }

   @Override
   public void surfaceCreated(SurfaceHolder h) {
      starten(h);
   }

   @Override
   public void surfaceChanged(SurfaceHolder h, int f, int w, int hh) { }

   @Override
   public void surfaceDestroyed(SurfaceHolder h) {
      stoppen();
   }

   // Rückkamera öffnen, Vorschau nahe 1280×720 mit Dauerfokus, Drehung an das Display anpassen und zwei
   // Bildpuffer (NV21 = 1,5 Byte je Pixel) bereitstellen; Fehler erscheinen im Hinweistext.
   // open the back camera, preview close to 1280×720 with continuous focus, match the display rotation and
   // provide two frame buffers (NV21 = 1.5 bytes per pixel); errors are shown in the hint text.
   private void starten(SurfaceHolder h) {
      try {
         int id = 0;
         Camera.CameraInfo info = new Camera.CameraInfo();
         for (int i = 0; i < Camera.getNumberOfCameras(); i++) {
            Camera.getCameraInfo(i, info);
            if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) { id = i; break; }
         }
         Camera.getCameraInfo(id, info);
         kamera = Camera.open(id);
         Camera.Parameters p = kamera.getParameters();
         Camera.Size best = null;
         for (Camera.Size s : p.getSupportedPreviewSizes()) {   // nahe 1280×720 / close to 1280×720
            if (best == null || Math.abs(s.width * s.height - 921600) < Math.abs(best.width * best.height - 921600))
               best = s;
         }
         if (best != null) p.setPreviewSize(best.width, best.height);
         List<String> fokus = p.getSupportedFocusModes();
         if (fokus != null && fokus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
            p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
         else if (fokus != null && fokus.contains(Camera.Parameters.FOCUS_MODE_AUTO))
            p.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);
         kamera.setParameters(p);
         Camera.Size gr = kamera.getParameters().getPreviewSize();
         breite = gr.width;
         hoehe = gr.height;
         int drehung = getWindowManager().getDefaultDisplay().getRotation();
         int grad = drehung == Surface.ROTATION_90 ? 90 : drehung == Surface.ROTATION_180 ? 180
               : drehung == Surface.ROTATION_270 ? 270 : 0;
         kamera.setDisplayOrientation((info.orientation - grad + 360) % 360);
         kamera.setPreviewDisplay(h);
         byte[] puffer = new byte[breite * hoehe * 3 / 2];
         kamera.addCallbackBuffer(puffer);
         kamera.addCallbackBuffer(new byte[puffer.length]);
         kamera.setPreviewCallbackWithBuffer(this);
         kamera.startPreview();
         if (Camera.Parameters.FOCUS_MODE_AUTO.equals(p.getFocusMode())) {
            try { kamera.autoFocus((ok, c) -> { }); } catch (RuntimeException e) { /* egal / ignore */ }
         }
      } catch (Exception e) {
         hinweis.setText(T.k("app_scan.kamera_nicht_verfuegbar", "text", e.getMessage()));
      }
   }

   // Vorschau anhalten und die Kamera freigeben (sonst bleibt sie für andere Apps gesperrt).
   // stop the preview and release the camera (otherwise it stays locked for other apps).
   private void stoppen() {
      if (kamera != null) {
         try {
            kamera.setPreviewCallbackWithBuffer(null);
            kamera.stopPreview();
         } catch (RuntimeException e) { /* schon gestoppt / already stopped */ }
         kamera.release();
         kamera = null;
      }
   }

   // Jedes Vorschaubild: ist der Dekoder frei, wird es im Hintergrund durchsucht, sonst sofort zurückgegeben.
   // Der Puffer geht erst nach dem Dekodieren an die Kamera zurück, damit sie ihn nicht überschreibt.
   // each preview frame: if the decoder is idle it is searched in the background, otherwise returned at once.
   // The buffer is only handed back to the camera after decoding so that it is not overwritten.
   @Override
   public void onPreviewFrame(byte[] daten, Camera c) {
      if (fertig || beschaeftigt) {
         if (kamera != null) kamera.addCallbackBuffer(daten);
         return;
      }
      beschaeftigt = true;
      final int w = breite, hh = hoehe;
      arbeiter.execute(() -> {
         String t = null;
         try {
            t = DataMatrixSucher.suchen(daten, w, hh, w);    // NV21: zuerst die Y-Ebene / Y plane first
         } catch (RuntimeException e) { /* Bild verwerfen / drop frame */ }
         final String text = t;
         runOnUiThread(() -> {
            beschaeftigt = false;
            if (text != null && !fertig) {
               fertig = true;
               setResult(RESULT_OK, new Intent().putExtra("text", text));
               finish();
            } else if (kamera != null) {
               kamera.addCallbackBuffer(daten);
            }
         });
      });
   }

   // Beim Verlassen die Kamera freigeben; sonst erledigt das surfaceDestroyed.
   // release the camera when leaving; otherwise surfaceDestroyed does it.
   @Override
   protected void onPause() {
      super.onPause();
      if (isFinishing()) stoppen();
   }

   // Kamera und Dekoder-Thread beenden. / stop the camera and the decoder thread.
   @Override
   protected void onDestroy() {
      stoppen();
      arbeiter.shutdownNow();
      super.onDestroy();
   }
}
