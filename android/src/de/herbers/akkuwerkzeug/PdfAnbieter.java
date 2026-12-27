// Mathias Akku-Werkzeug – Android-App (0.90)
// Kleiner eigener Inhaltsanbieter (statt AndroidX-FileProvider, den es im Raw-SDK-Bau nicht gibt): reicht das
// zuletzt geholte Prüfprotokoll-PDF aus dem App-Cache (cache/berichte) nur lesend und nur mit erteilter Freigabe
// (FLAG_GRANT_READ_URI_PERMISSION) an einen PDF-Betrachter weiter. Nicht exportiert, keine anderen Dateien.
// small own content provider (instead of the AndroidX FileProvider, which the raw SDK build lacks): hands the last
// fetched test report PDF from the app cache read-only and only with a granted permission to a PDF viewer.
// Lizenz / licence: GPL v2 oder später / GPL v2 or later.
package de.herbers.akkuwerkzeug;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/** Nur-Lese-Anbieter für die Bericht-PDFs im Cache. / read-only provider for the report PDFs in the cache. */
public class PdfAnbieter extends ContentProvider {
   public static final String AUTORITAET = "de.herbers.akkuwerkzeug.berichte";
   public static final String ORDNER = "berichte";
   /** 0.9.2: fester Name der vom Mac geholten App-Fassung. / fixed name of the app version fetched from the Mac. */
   public static final String APK = "Akku-Werkzeug-neu.apk";

   /** Dateiname ohne gefährliche Zeichen. / file name without dangerous characters. */
   public static String dateiname(String nummer) {
      return "Akkubericht_" + nummer.replaceAll("[^A-Za-z0-9_-]", "_") + ".pdf";
   }

   public static Uri uri(String name) {
      return new Uri.Builder().scheme("content").authority(AUTORITAET).appendPath(name).build();
   }

   /** Nur Dateien direkt im Ordner „berichte“, nur *.pdf. / only files directly in "berichte", only *.pdf. */
   private File datei(Uri u) throws FileNotFoundException {
      String n = u.getLastPathSegment();
      // 0.9.2: außer PDFs genau eine APK (neue App-Fassung vom Mac) / besides PDFs exactly one APK (new app version)
      if (n == null || !(n.matches("[A-Za-z0-9_-]+\\.pdf") || n.equals(APK))) throw new FileNotFoundException("unbekannt / unknown");
      File f = new File(new File(getContext().getCacheDir(), ORDNER), n);
      if (!f.isFile()) throw new FileNotFoundException(n);
      return f;
   }

   @Override public boolean onCreate() { return true; }

   /** Öffnet die Datei nur lesend; Schreibmodus wird abgelehnt. / opens the file read-only; write mode is refused. */
   @Override
   public ParcelFileDescriptor openFile(Uri u, String modus) throws FileNotFoundException {
      if (modus != null && modus.contains("w")) throw new FileNotFoundException("nur lesen / read only");
      return ParcelFileDescriptor.open(datei(u), ParcelFileDescriptor.MODE_READ_ONLY);
   }

   /** Liefert Name und Größe für den Betrachter (leer, wenn die Datei fehlt).
       Returns name and size for the viewer (empty if the file is missing). */
   @Override
   public Cursor query(Uri u, String[] spalten, String auswahl, String[] werte, String sortierung) {
      MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
      try {
         File f = datei(u);
         c.addRow(new Object[]{f.getName(), f.length()});
      } catch (FileNotFoundException x) {
         // leer / empty
      }
      return c;
   }

   /** Inhaltsart nach Endung (PDF oder APK). / content type by extension (PDF or APK). */
   @Override public String getType(Uri u) {
      return APK.equals(u.getLastPathSegment()) ? "application/vnd.android.package-archive" : "application/pdf";
   }
   @Override public Uri insert(Uri u, ContentValues v) { return null; }
   @Override public int delete(Uri u, String a, String[] w) { return 0; }
   @Override public int update(Uri u, ContentValues v, String a, String[] w) { return 0; }
}
