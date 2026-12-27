package de.nullturm.app;
import java.io.*;
import java.util.Arrays;

/** Verhaelt sich wie ein lesbarer NFC-Tag (NFC Forum Type 4) mit einer NDEF-Nachricht. Reines Java. */
public class TagCard {
  static final byte[] AID = {(byte) 0xD2, 0x76, 0, 0, (byte) 0x85, 1, 1}, OK = {(byte) 0x90, 0}, NOFILE = {0x6A, (byte) 0x82}, BAD = {0x6D, 0}, RANGE = {0x6B, 0};
  static final byte[] CC = {0, 15, 0x20, 0, (byte) 0xF0, 0, (byte) 0xF0, 4, 6, (byte) 0xE1, 4, 4, 0, 0, (byte) 0xFF};
  private static volatile byte[] file; private byte[] sel; private boolean app; private byte[] cur;
  public static void set(byte[] ndef) { if (ndef == null) { file = null; return; } byte[] f = new byte[ndef.length + 2]; f[0] = (byte) (ndef.length >> 8); f[1] = (byte) ndef.length; System.arraycopy(ndef, 0, f, 2, ndef.length); file = f; }
  static byte[] record(int tnf, byte[] type, byte[] p) { ByteArrayOutputStream o = new ByteArrayOutputStream(); boolean sr = p.length < 256; o.write(0xC0 | (sr ? 0x10 : 0) | tnf); o.write(type.length); if (!sr) { o.write(0); o.write(0); o.write(p.length >> 8); } o.write(p.length); o.write(type, 0, type.length); o.write(p, 0, p.length); return o.toByteArray(); }
  public static byte[] url(String u) throws IOException { int k = u.startsWith("https://") ? 4 : u.startsWith("http://") ? 3 : 0; byte[] r = u.substring(k == 4 ? 8 : k == 3 ? 7 : 0).getBytes("UTF-8"), p = new byte[r.length + 1]; p[0] = (byte) k; System.arraycopy(r, 0, p, 1, r.length); return record(1, new byte[]{'U'}, p); }
  private static void tlv(ByteArrayOutputStream o, int id, byte[] v) { o.write(id >> 8); o.write(id); o.write(v.length >> 8); o.write(v.length); o.write(v, 0, v.length); }
  public static byte[] wifi(String ssid, String pw) throws IOException { boolean open = pw == null || pw.length() == 0; ByteArrayOutputStream c = new ByteArrayOutputStream(), o = new ByteArrayOutputStream(); tlv(c, 0x1026, new byte[]{1}); tlv(c, 0x1045, ssid.getBytes("UTF-8")); tlv(c, 0x1003, new byte[]{0, (byte) (open ? 1 : 0x20)}); tlv(c, 0x100F, new byte[]{0, (byte) (open ? 1 : 8)}); if (!open) tlv(c, 0x1027, pw.getBytes("UTF-8")); byte[] m = new byte[6]; Arrays.fill(m, (byte) 255); tlv(c, 0x1020, m); tlv(o, 0x100E, c.toByteArray()); return record(2, "application/vnd.wfa.wsc".getBytes("US-ASCII"), o.toByteArray()); }
  public void reset() { app = false; sel = null; }
  public byte[] apdu(byte[] a) {
    if (a == null || a.length < 4) return BAD; int ins = a[1] & 255, p1 = a[2] & 255, p2 = a[3] & 255;
    if (ins == 0xA4) { int n = a.length > 4 ? a[4] & 255 : 0; if (a.length < 5 + n) return RANGE; byte[] d = Arrays.copyOfRange(a, 5, 5 + n);
      if (p1 == 4) { sel = null; app = Arrays.equals(d, AID) && file != null; cur = file; return app ? OK : NOFILE; }
      if (!app || n != 2 || (d[0] & 255) != 0xE1) return NOFILE; if (d[1] == 3) { sel = CC; return OK; } if (d[1] == 4) { sel = cur; return OK; } return NOFILE; }
    if (ins == 0xB0) { if (sel == null) return NOFILE; int off = p1 << 8 | p2, le = a.length > 4 ? a[4] & 255 : 0; if (le == 0) le = 256; if (off > sel.length) return RANGE; int n = Math.min(Math.min(le, 0xF0), sel.length - off); byte[] r = Arrays.copyOfRange(sel, off, off + n + 2); r[n] = (byte) 0x90; r[n + 1] = 0; return r; }
    return BAD;
  }
}
