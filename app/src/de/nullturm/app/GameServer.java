package de.nullturm.app;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;

/** Kleiner HTTP- und WebSocket-Server fuer das lokale Netz. Reines Java, ohne Android-Klassen. */
public class GameServer {
  public interface Host { void onOpen(int id); void onMessage(int id, String text); void onClose(int id); byte[] page() throws IOException; File apk(); }
  static final int MAX_MSG = 1 << 16, MAX_CLIENTS = 8, MAX_HTTP = 24;
  private final Host host; private ServerSocket ss; private volatile boolean on;
  private final Map<Integer, Client> clients = new ConcurrentHashMap<Integer, Client>();
  private final Semaphore slots = new Semaphore(MAX_HTTP); private int next = 1;
  public GameServer(Host h) { host = h; }

  public synchronized int start(int port) throws IOException {
    if (on) return ss.getLocalPort();
    ServerSocket s = null;
    for (int p = port; p < port + 10 && s == null; p++) {
      ServerSocket t = new ServerSocket(); t.setReuseAddress(true);
      try { t.bind(new InetSocketAddress(p)); s = t; } catch (IOException e) { t.close(); }
    }
    if (s == null) throw new IOException("Kein freier Port");
    ss = s; on = true; final ServerSocket srv = s;
    Thread th = new Thread("nt-accept") { public void run() { accept(srv); } }; th.setDaemon(true); th.start();
    return s.getLocalPort();
  }
  public synchronized void stop() { if (!on) return; on = false; try { ss.close(); } catch (IOException e) { } for (Client c : clients.values()) c.close(); clients.clear(); }

  private void accept(ServerSocket srv) {
    while (on) {
      final Socket s;
      try { s = srv.accept(); } catch (IOException e) { if (srv.isClosed()) return; continue; }
      if (!slots.tryAcquire()) { try { s.close(); } catch (IOException e) { } continue; }
      Thread t = new Thread("nt-conn") { public void run() {
        try { s.setTcpNoDelay(true); s.setSoTimeout(15000); handle(s); } catch (Exception e) { } finally { slots.release(); try { s.close(); } catch (IOException e) { } }
      } }; t.setDaemon(true); t.start();
    }
  }
  private static String line(InputStream in) throws IOException { ByteArrayOutputStream b = new ByteArrayOutputStream(); int c; while ((c = in.read()) >= 0 && c != '\n') { if (c != '\r') b.write(c); if (b.size() > 8192) throw new IOException("Zeile zu lang"); } return c < 0 && b.size() == 0 ? null : b.toString("ISO-8859-1"); }

  private void handle(Socket s) throws Exception {
    InputStream in = new BufferedInputStream(s.getInputStream()); OutputStream out = s.getOutputStream();
    String rq = line(in); if (rq == null) return; String[] r = rq.split(" "); if (r.length < 2) return;
    Map<String, String> h = new HashMap<String, String>(); String l; int n = 0;
    while ((l = line(in)) != null && l.length() > 0) { if (++n > 60) return; int i = l.indexOf(':'); if (i > 0) h.put(l.substring(0, i).trim().toLowerCase(Locale.ROOT), l.substring(i + 1).trim()); }
    String path = r[1]; int q = path.indexOf('?'); if (q >= 0) path = path.substring(0, q);
    if (!r[0].equals("GET") && !r[0].equals("HEAD")) { head(out, "405 Method Not Allowed", "text/plain", 0, ""); return; }
    boolean body = r[0].equals("GET");
    if (path.equals("/ws")) { ws(s, in, out, h); return; }
    if (path.equals("/") || path.equals("/index.html")) { byte[] b = host.page(); head(out, "200 OK", "text/html; charset=utf-8", b.length, ""); if (body) out.write(b); out.flush(); return; }
    if (path.equals("/Nullturm.apk") && host.apk() != null) {
      File f = host.apk(); head(out, "200 OK", "application/vnd.android.package-archive", f.length(), "Content-Disposition: attachment; filename=\"Nullturm.apk\"\r\n");
      if (body) { FileInputStream fi = new FileInputStream(f); try { byte[] b = new byte[32768]; int k; while ((k = fi.read(b)) > 0) out.write(b, 0, k); } finally { fi.close(); } } out.flush(); return;
    }
    head(out, "404 Not Found", "text/plain", 0, "");
  }
  private static void head(OutputStream out, String st, String ct, long len, String extra) throws IOException { out.write(("HTTP/1.1 " + st + "\r\nContent-Type: " + ct + "\r\nContent-Length: " + len + "\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n" + extra + "\r\n").getBytes("ISO-8859-1")); out.flush(); }

  static final String B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  static String b64(byte[] d) { StringBuilder b = new StringBuilder(); for (int i = 0; i < d.length; i += 3) { int v = (d[i] & 255) << 16 | (i + 1 < d.length ? (d[i + 1] & 255) << 8 : 0) | (i + 2 < d.length ? d[i + 2] & 255 : 0); b.append(B64.charAt(v >> 18)).append(B64.charAt(v >> 12 & 63)).append(i + 1 < d.length ? B64.charAt(v >> 6 & 63) : '=').append(i + 2 < d.length ? B64.charAt(v & 63) : '='); } return b.toString(); }

  private void ws(Socket s, InputStream in, OutputStream out, Map<String, String> h) throws Exception {
    String key = h.get("sec-websocket-key"), og = h.get("origin");
    // Nur Seiten dieses Servers und die App selbst duerfen sich verbinden
    boolean ok = og == null || og.equals("http://" + h.get("host")) || og.equals("http://localhost") || og.equals("null") || og.equals("file://");
    if (key == null || !ok || clients.size() >= MAX_CLIENTS) { head(out, "403 Forbidden", "text/plain", 0, ""); return; }
    String ac = b64(MessageDigest.getInstance("SHA-1").digest((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").getBytes("ISO-8859-1")));
    out.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + ac + "\r\n\r\n").getBytes("ISO-8859-1")); out.flush();
    int id; synchronized (this) { id = next++; } Client c = new Client(id, s, out); clients.put(id, c); c.start(); host.onOpen(id);
    try {
      s.setSoTimeout(20000); DataInputStream d = new DataInputStream(in); ByteArrayOutputStream msg = new ByteArrayOutputStream();
      while (on) {
        int a = d.readUnsignedByte(), b = d.readUnsignedByte(), op = a & 15; long len = b & 127;
        if (len == 126) len = d.readUnsignedShort(); else if (len == 127) len = d.readLong();
        if ((b & 128) == 0 || len < 0 || len + msg.size() > MAX_MSG) break;
        byte[] m = new byte[4]; d.readFully(m); byte[] p = new byte[(int) len]; d.readFully(p); for (int i = 0; i < p.length; i++) p[i] ^= m[i & 3];
        if (op == 8) break; if (op == 9) { c.ctl(10, p); continue; } if (op == 10) continue;
        if (op > 2) break; msg.write(p); if ((a & 128) != 0) { host.onMessage(id, new String(msg.toByteArray(), StandardCharsets.UTF_8)); msg.reset(); }
      }
    } catch (IOException e) { } finally { clients.remove(id); c.close(); host.onClose(id); }
  }
  /** Nachrichten mit 's' am Anfang sind Momentaufnahmen: nur die neueste zaehlt. */
  public void send(int id, String text) { Client c = clients.get(id); if (c != null) c.put(text); }
  public void kick(int id) { Client c = clients.get(id); if (c != null) c.bye(); }

  static class Client extends Thread {
    final Socket s; final OutputStream out; private final ArrayDeque<byte[]> q = new ArrayDeque<byte[]>(); private byte[] snap; private boolean end, last; private long ping = System.currentTimeMillis();
    Client(int id, Socket s, OutputStream o) { super("nt-send-" + id); setDaemon(true); this.s = s; out = o; }
    static byte[] frame(int op, byte[] p) { int n = p.length, h = n < 126 ? 2 : n < 65536 ? 4 : 10; byte[] f = new byte[h + n]; f[0] = (byte) (128 | op); if (h == 2) f[1] = (byte) n; else if (h == 4) { f[1] = 126; f[2] = (byte) (n >> 8); f[3] = (byte) n; } else { f[1] = 127; for (int i = 0; i < 8; i++) f[2 + i] = (byte) ((long) n >> (56 - 8 * i)); } System.arraycopy(p, 0, f, h, n); return f; }
    synchronized void put(String t) { byte[] f = frame(1, t.getBytes(StandardCharsets.UTF_8)); if (t.startsWith("s")) snap = f; else { q.add(f); if (q.size() > 2000) { close(); return; } } notify(); }
    synchronized void ctl(int op, byte[] p) { q.add(frame(op, p)); notify(); }
    synchronized void bye() { last = true; notify(); }
    synchronized void close() { end = true; notify(); try { s.close(); } catch (IOException e) { } }
    public void run() {
      try { while (true) { byte[] f; synchronized (this) {
            while (!end && q.isEmpty() && snap == null && !last) { wait(1000); if (System.currentTimeMillis() - ping > 5000) { ping = System.currentTimeMillis(); q.add(frame(9, new byte[0])); } }
            if (end) return; if (!q.isEmpty()) f = q.poll(); else if (snap != null) { f = snap; snap = null; } else { out.write(frame(8, new byte[0])); out.flush(); close(); return; } }
          out.write(f); out.flush(); } } catch (Exception e) { close(); }
    }
  }
  /** Eigene Adressen im lokalen Netz, Hotspot zuerst. */
  public static List<String> addresses() {
    List<String[]> l = new ArrayList<String[]>();
    try { for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) { String nm = n.getName().toLowerCase(Locale.ROOT); if (!n.isUp() || n.isLoopback() || nm.startsWith("rmnet") || nm.startsWith("ccmni") || nm.startsWith("tun") || nm.startsWith("dummy") || nm.startsWith("pdp") || nm.startsWith("clat") || nm.startsWith("v4-")) continue;
        for (InetAddress a : Collections.list(n.getInetAddresses())) if (a instanceof Inet4Address && a.isSiteLocalAddress()) { String ip = a.getHostAddress(); int r = nm.startsWith("ap") || nm.startsWith("swlan") || nm.startsWith("softap") ? 0 : nm.startsWith("wlan") ? (ip.endsWith(".1") ? 1 : 2) : nm.startsWith("rndis") || nm.startsWith("usb") || nm.startsWith("bt") ? 4 : 3; l.add(new String[]{"" + r, ip}); } } } catch (Exception e) { }
    Collections.sort(l, new Comparator<String[]>() { public int compare(String[] a, String[] b) { return a[0].compareTo(b[0]); } });
    List<String> o = new ArrayList<String>(); for (String[] a : l) o.add(a[1]); return o;
  }
}
