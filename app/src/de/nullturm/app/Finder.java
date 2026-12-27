package de.nullturm.app;
import java.io.IOException;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Raeume im selben Netz finden. Der Gastgeber antwortet nur, solange sein Raum offen ist. Reines Java, ohne Android-Klassen. */
public class Finder {
  public interface Found { void onRoom(String ip, String info); }
  public interface Binder { void bind(DatagramSocket s) throws Exception; }
  public static final int PORT = 8079; static final byte[] ASK = "NT?1".getBytes(StandardCharsets.US_ASCII); static final String ANS = "NT!1";
  private volatile String info; private DatagramSocket host, seek;

  // Gastgeber
  public synchronized void room(String json) {
    info = json; if (json == null) { if (host != null) host.close(); host = null; return; } if (host != null && !host.isClosed()) return;
    final DatagramSocket s; try { s = new DatagramSocket(null); s.setReuseAddress(true); s.bind(new InetSocketAddress(PORT)); } catch (IOException e) { return; } host = s;
    Thread t = new Thread("nt-room") { public void run() { byte[] b = new byte[64]; while (!s.isClosed()) try { DatagramPacket p = new DatagramPacket(b, b.length); s.receive(p); String i = info; if (i == null || !same(p) || !near(p.getAddress())) continue; byte[] a = (ANS + i).getBytes(StandardCharsets.UTF_8); s.send(new DatagramPacket(a, a.length, p.getSocketAddress())); } catch (IOException e) { if (s.isClosed()) return; } } }; t.setDaemon(true); t.start();
  }
  private static boolean near(InetAddress a) { return a instanceof Inet4Address && (a.isSiteLocalAddress() || a.isLoopbackAddress()); }
  private static boolean same(DatagramPacket p) { if (p.getLength() != ASK.length) return false; for (int i = 0; i < ASK.length; i++) if (p.getData()[i] != ASK[i]) return false; return true; }

  // Gast: erst Rundruf, dann zusaetzlich jede Adresse einzeln, weil manche Router Rundrufe schlucken
  public synchronized void find(final List<String> own, Binder bind, final Found f) {
    stopFind(); final DatagramSocket s; try { s = new DatagramSocket(); s.setBroadcast(true); if (bind != null) try { bind.bind(s); } catch (Exception e) { } } catch (IOException e) { return; } seek = s;
    Thread r = new Thread("nt-find-in") { public void run() { byte[] b = new byte[600]; while (!s.isClosed()) try { DatagramPacket p = new DatagramPacket(b, b.length); s.receive(p); String t = new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8); if (t.startsWith(ANS) && near(p.getAddress())) f.onRoom(p.getAddress().getHostAddress(), t.substring(ANS.length())); } catch (IOException e) { if (s.isClosed()) return; } } }; r.setDaemon(true); r.start();
    Thread o = new Thread("nt-find-out") { public void run() { try { for (int n = 0; !s.isClosed(); n++) { ask(s, "255.255.255.255"); for (String ip : own) { String net = ip.substring(0, ip.lastIndexOf('.') + 1); ask(s, net + "255"); if (n % 6 == 1) for (int i = 1; i < 255 && !s.isClosed(); i++) { if (!ip.equals(net + i)) ask(s, net + i); Thread.sleep(3); } } Thread.sleep(1200); } } catch (InterruptedException e) { } } }; o.setDaemon(true); o.start();
  }
  private static void ask(DatagramSocket s, String ip) { try { s.send(new DatagramPacket(ASK, ASK.length, InetAddress.getByName(ip), PORT)); } catch (Exception e) { } }
  public synchronized void stopFind() { if (seek != null) seek.close(); seek = null; }
}
