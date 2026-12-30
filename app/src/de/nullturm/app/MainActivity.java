package de.nullturm.app;
import android.Manifest;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.*;
import android.nfc.NfcAdapter;
import android.nfc.cardemulation.CardEmulation;
import android.net.wifi.WifiManager;
import android.os.*;
import android.view.*;
import android.webkit.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

public class MainActivity extends Activity implements GameServer.Host {
  static final String HOME = "http://localhost/index.html"; static final int FILE = 1, SAVE = 2, P_CAM = 3, P_WIFI = 4;
  private WebView web; private GameServer server; private int port; private byte[] page; private String saveText;
  private ValueCallback<Uri[]> chooser; private PermissionRequest camReq; private WifiManager.LocalOnlyHotspotReservation spot; private boolean starting;
  private final Handler ui = new Handler(Looper.getMainLooper()); private final StringBuilder queue = new StringBuilder(); private boolean posted;

  @Override protected void onCreate(Bundle b) {
    super.onCreate(b); Window w = getWindow(); w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    if (Build.VERSION.SDK_INT >= 28) try { WindowManager.LayoutParams p = w.getAttributes(); WindowManager.LayoutParams.class.getField("layoutInDisplayCutoutMode").setInt(p, Build.VERSION.SDK_INT >= 30 ? 3 : 1); w.setAttributes(p); } catch (Exception e) { }
    server = new GameServer(this); web = new WebView(this); web.setBackgroundColor(Color.rgb(7, 10, 18)); web.setOverScrollMode(View.OVER_SCROLL_NEVER); setContentView(web);
    WebSettings s = web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setMediaPlaybackRequiresUserGesture(false); s.setAllowFileAccess(false); s.setAllowContentAccess(false); s.setTextZoom(100);
    web.addJavascriptInterface(new Bridge(), "NT");
    web.setWebViewClient(new WebViewClient() {
      @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
        Uri u = r.getUrl(); if (!"localhost".equals(u.getHost())) return null;
        if ("/index.html".equals(u.getPath()) || "/".equals(u.getPath())) try { return new WebResourceResponse("text/html", "utf-8", getAssets().open("index.html")); } catch (IOException e) { }
        return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", new HashMap<String, String>(), new ByteArrayInputStream(new byte[0]));
      }
      @Override public boolean shouldOverrideUrlLoading(WebView v, String u) { if (u.startsWith("http://localhost/")) return false; if (u.startsWith("https://") || u.startsWith("http://")) try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u))); } catch (Exception e) { } return true; }
    });
    web.setWebChromeClient(new WebChromeClient() {
      @Override public void onPermissionRequest(final PermissionRequest r) { ui.post(new Runnable() { public void run() {
        boolean cam = "localhost".equals(r.getOrigin().getHost()) && Arrays.asList(r.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE); if (!cam) { r.deny(); return; }
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) r.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE}); else { camReq = r; requestPermissions(new String[]{Manifest.permission.CAMERA}, P_CAM); } } }); }
      @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) { if (chooser != null) chooser.onReceiveValue(null); chooser = cb; boolean img = p.getAcceptTypes().length > 0 && p.getAcceptTypes()[0].startsWith("image");
        try { startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType(img ? "image/*" : "*/*"), FILE); } catch (Exception e) { chooser = null; return false; } return true; }
    });
    if (b == null) login(getIntent()); web.loadUrl(HOME); full(); backHook();
  }
  @SuppressWarnings("deprecation") private void full() { getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION); }
  @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) full(); }
  /** WLAN-Stromsparen aus, solange das Spiel offen ist. Sonst kommen Pakete buendelweise und das Bild beim Mitspieler ruckelt. */
  private WifiManager.WifiLock fast;
  private void fastWifi(boolean on) { try { if (fast == null) { if (!on) return; fast = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createWifiLock(Build.VERSION.SDK_INT >= 29 ? 4 : 3, "nullturm"); fast.setReferenceCounted(false); }
    if (on && !fast.isHeld()) fast.acquire(); else if (!on && fast.isHeld()) fast.release(); } catch (Exception e) { } }
  @Override protected void onPause() { super.onPause(); fastWifi(false); prefer(false); web.onPause(); }
  @Override protected void onResume() { super.onResume(); fastWifi(true); prefer(true); web.onResume(); full(); }
  @Override protected void onDestroy() { TagCard.set(null); finder.room(null); finder.stopFind(); hear(false); bindLan(false); server.stop(); closeSpot(); web.destroy(); super.onDestroy(); }
  /** Neuere Android-Versionen melden die Zurueck-Geste nur noch ueber diesen Weg. */
  private void backHook() { if (Build.VERSION.SDK_INT < 33) return; try { Class<?> cb = Class.forName("android.window.OnBackInvokedCallback"); Object d = Activity.class.getMethod("getOnBackInvokedDispatcher").invoke(this);
      Object p = java.lang.reflect.Proxy.newProxyInstance(cb.getClassLoader(), new Class<?>[]{cb}, new java.lang.reflect.InvocationHandler() { public Object invoke(Object o, java.lang.reflect.Method m, Object[] a) { String n = m.getName(); if (n.equals("onBackInvoked")) back(); if (n.equals("hashCode")) return System.identityHashCode(o); if (n.equals("equals")) return o == a[0]; if (n.equals("toString")) return "NtBack"; return null; } });
      Class.forName("android.window.OnBackInvokedDispatcher").getMethod("registerOnBackInvokedCallback", int.class, cb).invoke(d, 0, p); } catch (Exception e) { } }
  @Override public void onBackPressed() { back(); }
  private void back() { web.evaluateJavascript("window.ntBack?ntBack():false", new ValueCallback<String>() { public void onReceiveValue(String v) { if (!"true".equals(v)) moveTaskToBack(true); } }); }
  @Override protected void onActivityResult(int rq, int rs, Intent d) {
    Uri u = rs == RESULT_OK && d != null ? d.getData() : null;
    if (rq == FILE && chooser != null) { chooser.onReceiveValue(u == null ? null : new Uri[]{u}); chooser = null; }
    if (rq == SAVE) { boolean ok = false; if (u != null && saveText != null) try { OutputStream o = getContentResolver().openOutputStream(u); o.write(saveText.getBytes(StandardCharsets.UTF_8)); o.close(); ok = true; } catch (Exception e) { } saveText = null; js("ntSaved(" + ok + ")"); }
  }
  @Override public void onRequestPermissionsResult(int rq, String[] p, int[] g) {
    if (rq == P_CAM && camReq != null) { if (g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED) camReq.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE}); else camReq.deny(); camReq = null; }
    if (rq == P_WIFI) { if (missing().isEmpty()) hotspot(); else hot("perm", null, null); }
  }
  private void js(final String c) { synchronized (queue) { queue.append(c).append(";\n"); if (posted) return; posted = true; } ui.post(new Runnable() { public void run() { String s; synchronized (queue) { s = queue.toString(); queue.setLength(0); posted = false; } web.evaluateJavascript(s, null); } }); }

  // Rueckkehr von der Anmeldung im Browser: nullturm://login?code=...
  private volatile String login = "";
  private void login(Intent i) { Uri u = i == null ? null : i.getData(); if (u != null && "nullturm".equals(u.getScheme()) && "login".equals(u.getHost()) && u.getEncodedQuery() != null) { login = u.getEncodedQuery(); i.setData(null); } }
  @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); login(i); js("window.ntLogin&&ntLogin()"); }

  // Server
  public void onOpen(int id) { js("ntIn(" + id + ",'open')"); }
  public void onMessage(int id, String t) { js("ntIn(" + id + ",'msg'," + JSONObject.quote(t).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029") + ")"); }
  public void onClose(int id) { js("ntIn(" + id + ",'close')"); }
  public File apk() { return new File(getPackageCodePath()); }
  public synchronized byte[] page() throws IOException { if (page == null) { InputStream in = getAssets().open("index.html"); ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] b = new byte[16384]; int n; while ((n = in.read(b)) > 0) o.write(b, 0, n); in.close(); page = new String(o.toByteArray(), StandardCharsets.UTF_8).replaceFirst("<body>", "<body><script>window.NTHOST=1</script>").getBytes(StandardCharsets.UTF_8); } return page; }

  // WLAN: das Netz, in dem das Handy als normaler Teilnehmer steckt
  private final Finder finder = new Finder(); private WifiManager.MulticastLock lock;
  private Network lan() { try { ConnectivityManager c = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE); Network eth = null; for (Network n : c.getAllNetworks()) { NetworkCapabilities k = c.getNetworkCapabilities(n); if (k == null || k.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue; if (k.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return n; if (k.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) eth = n; } return eth; } catch (Exception e) { return null; } }
  private List<String> lanIps() { List<String> l = new ArrayList<String>(); try { Network n = lan(); if (n != null) for (LinkAddress a : ((ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE)).getLinkProperties(n).getLinkAddresses()) if (a.getAddress() instanceof java.net.Inet4Address && a.getAddress().isSiteLocalAddress()) l.add(a.getAddress().getHostAddress()); } catch (Exception e) { } return l; }
  private synchronized void hear(boolean on) { try { if (lock == null) { lock = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createMulticastLock("nullturm"); lock.setReferenceCounted(false); } if (on) lock.acquire(); else if (lock.isHeld()) lock.release(); } catch (Exception e) { } }
  private void bindLan(boolean on) { try { ((ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE)).bindProcessToNetwork(on ? lan() : null); } catch (Exception e) { } }

  // Hotspot
  private List<String> missing() { List<String> l = new ArrayList<String>(); String[] a = Build.VERSION.SDK_INT >= 33 ? new String[]{"android.permission.NEARBY_WIFI_DEVICES", Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION} : new String[]{Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION}; for (String p : a) if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) l.add(p); return l; }
  private void hot(String err, String ssid, String pw) { try { JSONObject o = new JSONObject(); if (err != null) o.put("err", err); else { o.put("ssid", ssid); o.put("pw", pw == null ? "" : pw); } js("ntHot(" + o + ")"); } catch (JSONException e) { } }
  private void closeSpot() { if (spot != null) try { spot.close(); } catch (Exception e) { } spot = null; }
  private static String strip(String s) { return s != null && s.length() > 1 && s.startsWith("\"") && s.endsWith("\"") ? s.substring(1, s.length() - 1) : s; }
  @SuppressWarnings("deprecation") private void report() {
    String ssid = null, pw = null;
    if (Build.VERSION.SDK_INT >= 30) try { Object c = spot.getClass().getMethod("getSoftApConfiguration").invoke(spot); ssid = strip((String) c.getClass().getMethod("getSsid").invoke(c)); pw = (String) c.getClass().getMethod("getPassphrase").invoke(c); } catch (Exception e) { }
    if (ssid == null) try { android.net.wifi.WifiConfiguration c = spot.getWifiConfiguration(); ssid = strip(c.SSID); pw = strip(c.preSharedKey); } catch (Exception e) { }
    if (ssid == null) hot("fail", null, null); else hot(null, ssid, pw);
  }
  private void hotspot() {
    if (Build.VERSION.SDK_INT < 26) { hot("old", null, null); return; } if (spot != null) { report(); return; } if (starting) return;
    List<String> m = missing(); if (!m.isEmpty()) { requestPermissions(m.toArray(new String[0]), P_WIFI); return; }
    try { starting = true; WifiManager wm = (WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE); wm.startLocalOnlyHotspot(new WifiManager.LocalOnlyHotspotCallback() {
        @Override public void onStarted(WifiManager.LocalOnlyHotspotReservation r) { starting = false; spot = r; ui.postDelayed(new Runnable() { public void run() { if (spot != null) report(); } }, 900); }
        @Override public void onStopped() { spot = null; hot("stop", null, null); }
        @Override public void onFailed(int c) { starting = false; hot(c == 3 ? "busy" : "fail", null, null); } }, ui);
    } catch (SecurityException e) { starting = false; hot("loc", null, null); } catch (Exception e) { starting = false; hot("fail", null, null); }
  }

  // NFC: das Handy gibt sich als Tag aus, solange die App vorne ist
  private void prefer(boolean on) { try { NfcAdapter a = NfcAdapter.getDefaultAdapter(this); if (a == null) return; CardEmulation c = CardEmulation.getInstance(a); if (on) c.setPreferredService(this, new ComponentName(this, TagService.class)); else c.unsetPreferredService(this); } catch (Exception e) { } }

  private Updater updater; // entsteht erst beim Tippen auf Update, damit ein Fehler darin den Start nicht stoeren kann

  /** Hoechste Bildrate anfordern. Ohne Bitte laufen Spiele ab Android 15 nur mit 60. Laeuft erst, wenn das Spiel danach fragt, damit ein Fehler hier den Start nicht stoeren kann */
  private String takt = "nicht gefragt";
  private void takt(int hz) {
    if (Build.VERSION.SDK_INT < 23) return; Display d = getWindowManager().getDefaultDisplay(); Display.Mode jetzt = d.getMode(), gut = null;
    for (Display.Mode m : d.getSupportedModes()) if (m.getPhysicalWidth() == jetzt.getPhysicalWidth() && m.getPhysicalHeight() == jetzt.getPhysicalHeight() && m.getRefreshRate() < hz + 1 && (gut == null || m.getRefreshRate() > gut.getRefreshRate())) gut = m;
    if (gut != null) { WindowManager.LayoutParams p = getWindow().getAttributes(); p.preferredDisplayModeId = gut.getModeId(); getWindow().setAttributes(p); takt = Math.round(gut.getRefreshRate()) + ""; }
    if (Build.VERSION.SDK_INT >= 35) try { View.class.getMethod("setRequestedFrameRate", float.class).invoke(web, (float) hz); Window.class.getMethod("setFrameRatePowerSavingsBalanced", boolean.class).invoke(getWindow(), false); } catch (Throwable e) { takt += ", Wunsch fehlt"; }
  }
  /** Was das Handy ueber Bildrate und Bremsen verraet, fuer die Seite "Tempo messen" */
  private String geraet() {
    JSONObject o = new JSONObject(); StringBuilder s = new StringBuilder();
    try { Display d = getWindowManager().getDefaultDisplay(); o.put("hz", Math.round(d.getRefreshRate())); TreeSet<Integer> r = new TreeSet<Integer>(); for (Display.Mode m : d.getSupportedModes()) r.add(Math.round(m.getRefreshRate())); for (int i : r) s.append(s.length() > 0 ? "/" : "").append(i); o.put("kann", s.toString()); o.put("bestellt", takt); } catch (Throwable e) { }
    try { o.put("sparen", ((PowerManager) getSystemService(POWER_SERVICE)).isPowerSaveMode()); } catch (Throwable e) { }
    if (Build.VERSION.SDK_INT >= 29) try { o.put("hitze", PowerManager.class.getMethod("getCurrentThermalStatus").invoke(getSystemService(POWER_SERVICE))); } catch (Throwable e) { }
    if (Build.VERSION.SDK_INT >= 31) try { Object g = getSystemService("game"); o.put("modus", g.getClass().getMethod("getGameMode").invoke(g)); } catch (Throwable e) { }
    if (Build.VERSION.SDK_INT >= 26) try { o.put("web", ((android.content.pm.PackageInfo) WebView.class.getMethod("getCurrentWebViewPackage").invoke(null)).versionName); } catch (Throwable e) { }
    return o.toString();
  }

  class Bridge {
    @JavascriptInterface public void takt(final int hz) { ui.post(new Runnable() { public void run() { try { MainActivity.this.takt(hz); } catch (Throwable e) { } } }); }
    @JavascriptInterface public String geraet() { try { return MainActivity.this.geraet(); } catch (Throwable e) { return "{}"; } }
    /** Neue Version laden und das Installationsfenster oeffnen. Den Stand meldet ntUpd(was, prozent) */
    @JavascriptInterface public void update(String version, int nummer) { try { if (updater == null) updater = new Updater(MainActivity.this, new Updater.Sag() { public void stand(String was, int prozent) { js("window.ntUpd&&ntUpd('" + was + "'," + prozent + ")"); } }); updater.los(version, nummer); } catch (Throwable e) { js("window.ntUpd&&ntUpd('zu',0)"); } }
    /** "aus" (NFC abgeschaltet), "fehlt" oder "ok" */
    @JavascriptInterface public String nfc(String kind, String a, String b) { try { if ("wifi".equals(kind)) TagCard.set(TagCard.wifi(a, b)); else if ("url".equals(kind)) TagCard.set(TagCard.url(a)); else TagCard.set(null); NfcAdapter n = NfcAdapter.getDefaultAdapter(MainActivity.this); if (n == null || !getPackageManager().hasSystemFeature(PackageManager.FEATURE_NFC_HOST_CARD_EMULATION)) return "fehlt"; return n.isEnabled() ? "ok" : "aus"; } catch (Exception e) { return "fehlt"; } }
    @JavascriptInterface public String start() { try { port = server.start(8080); JSONArray a = new JSONArray(); for (String ip : GameServer.addresses()) a.put(ip + ":" + port); return a.toString(); } catch (Exception e) { return "[]"; } }
    /** Eigene Adressen im WLAN, ohne die des eigenen Hotspots */
    @JavascriptInterface public String lans() { return new JSONArray(lanIps()).toString(); }
    @JavascriptInterface public void room(String info) { hear(true); finder.room(info); }
    @JavascriptInterface public void find(boolean on) { if (!on) { finder.stopFind(); hear(false); return; } hear(true); final Network n = MainActivity.this.lan(); finder.find(lanIps(), n == null ? null : new Finder.Binder() { public void bind(java.net.DatagramSocket s) throws Exception { n.bindSocket(s); } }, new Finder.Found() { public void onRoom(String ip, String info) { js("ntRoom(" + JSONObject.quote(ip) + "," + JSONObject.quote(info).replace("\u2028", "").replace("\u2029", "") + ")"); } }); }
    /** Als Gast ueber das WLAN gehen, auch wenn es kein Internet hat und mobile Daten an sind */
    @JavascriptInterface public void lan(boolean on) { bindLan(on); }
    @JavascriptInterface public void stop() { finder.room(null); hear(false); server.stop(); server = new GameServer(MainActivity.this); ui.post(new Runnable() { public void run() { closeSpot(); } }); }
    @JavascriptInterface public void send(int id, String t) { server.send(id, t); }
    @JavascriptInterface public void kick(int id) { server.kick(id); }
    @JavascriptInterface public void hotspot() { ui.post(new Runnable() { public void run() { MainActivity.this.hotspot(); } }); }
    @JavascriptInterface public String loginCode() { String c = login; login = ""; return c; }
    @JavascriptInterface public void share(final String t) { ui.post(new Runnable() { public void run() { try { startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, t), "Einladung verschicken")); } catch (Exception e) { } } }); }
    @JavascriptInterface public void copy(final String t) { ui.post(new Runnable() { public void run() { ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Nullturm", t)); } }); }
    @JavascriptInterface public void save(final String name, final String t) { ui.post(new Runnable() { public void run() { saveText = t; try { startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain").putExtra(Intent.EXTRA_TITLE, name), SAVE); } catch (Exception e) { js("ntSaved(false)"); } } }); }
  }
}
