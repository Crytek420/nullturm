package de.nullturm.app;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageInfo;
import android.net.Uri;
import java.io.*;
import java.net.*;

/** Holt die neue App von der Webseite des Spiels und oeffnet danach das Installationsfenster von Android.
 *  Die Adresse steht fest im Code. Installieren kann Android nur Dateien, die mit demselben Schluessel signiert sind. */
class Updater {
  static final String WO = "https://crytek420.github.io/nullturm/Nullturm-", TYP = "application/vnd.android.package-archive";
  static final long MAX = 80L << 20;
  interface Sag { void stand(String was, int prozent); }
  private final Activity a; private final Sag sag; private boolean an;
  Updater(Activity a, Sag sag) { this.a = a; this.sag = sag; }
  static File datei(Context c) { return new File(new File(c.getCacheDir(), "update"), "Nullturm.apk"); }

  /** Zustaende fuer das Spiel: lade (mit Prozent), fertig, netz, platz, datei, zu */
  void los(final String v, final int nr) {
    if (v == null || !v.matches("[0-9]{1,3}\\.[0-9]{1,3}")) { sag.stand("datei", 0); return; }
    synchronized (this) { if (an) return; an = true; }
    new Thread(new Runnable() { public void run() {
      String was;
      try { File f = datei(a); if (!passt(f, nr)) { hole(new URL(WO + v + ".apk"), f); if (!passt(f, nr)) { f.delete(); throw new IOException("datei"); } } was = "fertig"; }
      catch (IOException e) { String m = e.getMessage(); was = "datei".equals(m) || "platz".equals(m) ? m : "netz"; }
      catch (Exception e) { was = "netz"; }
      synchronized (Updater.this) { an = false; }
      if ("fertig".equals(was)) oeffne(); else sag.stand(was, 0);
    } }, "nt-update").start();
  }

  private void hole(URL u, File ziel) throws IOException {
    File ordner = ziel.getParentFile(), teil = new File(ordner, "teil"); ordner.mkdirs(); ziel.delete();
    HttpURLConnection c = (HttpURLConnection) u.openConnection(); c.setConnectTimeout(15000); c.setReadTimeout(20000); c.setUseCaches(false); c.setRequestProperty("Accept-Encoding", "identity");
    InputStream in = null; OutputStream o = null;
    try {
      if (c.getResponseCode() != 200) throw new IOException("netz");
      long n = c.getContentLength(), da = 0; if (n > MAX) throw new IOException("datei"); if (ordner.getUsableSpace() < Math.max(n, 0) + (8L << 20)) throw new IOException("platz");
      in = c.getInputStream(); o = new FileOutputStream(teil); byte[] b = new byte[32768]; int k, alt = -1;
      while ((k = in.read(b)) > 0) { o.write(b, 0, k); da += k; if (da > MAX) throw new IOException("datei"); int p = n > 0 ? (int) (da * 100 / n) : 0; if (p != alt) { alt = p; sag.stand("lade", p); } }
      o.close(); o = null;
      if (n > 0 && da != n) throw new IOException("netz");
      if (!teil.renameTo(ziel)) throw new IOException("platz");
    } finally { if (o != null) try { o.close(); } catch (IOException e) { } if (in != null) try { in.close(); } catch (IOException e) { } c.disconnect(); teil.delete(); }
  }

  /** Ganze, lesbare App mit unserem Namen und mindestens der erwarteten Nummer? */
  private boolean passt(File f, int nr) { try { if (!f.isFile()) return false; PackageInfo p = a.getPackageManager().getPackageArchiveInfo(f.getPath(), 0); return p != null && a.getPackageName().equals(p.packageName) && p.versionCode >= nr; } catch (Exception e) { return false; } }

  private void oeffne() { a.runOnUiThread(new Runnable() { public void run() {
    try { a.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse("content://" + a.getPackageName() + ".update/Nullturm.apk"), TYP).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)); sag.stand("fertig", 100); }
    catch (Exception e) { sag.stand("zu", 0); }
  } }); }
}
