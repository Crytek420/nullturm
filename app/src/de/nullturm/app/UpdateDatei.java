package de.nullturm.app;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

/** Reicht genau eine Datei an das Installationsfenster weiter: die geladene neue App, nur zum Lesen. */
public class UpdateDatei extends ContentProvider {
  @Override public boolean onCreate() { return true; }
  @Override public String getType(Uri u) { return Updater.TYP; }
  @Override public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException { if (!"r".equals(mode)) throw new FileNotFoundException(); return ParcelFileDescriptor.open(Updater.datei(getContext()), ParcelFileDescriptor.MODE_READ_ONLY); }
  @Override public Cursor query(Uri u, String[] sp, String w, String[] wa, String s) {
    if (sp == null) sp = new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}; Object[] z = new Object[sp.length];
    for (int i = 0; i < sp.length; i++) z[i] = OpenableColumns.DISPLAY_NAME.equals(sp[i]) ? "Nullturm.apk" : OpenableColumns.SIZE.equals(sp[i]) ? (Object) Updater.datei(getContext()).length() : null;
    MatrixCursor c = new MatrixCursor(sp, 1); c.addRow(z); return c; }
  @Override public Uri insert(Uri u, ContentValues v) { return null; }
  @Override public int delete(Uri u, String w, String[] a) { return 0; }
  @Override public int update(Uri u, ContentValues v, String w, String[] a) { return 0; }
}
