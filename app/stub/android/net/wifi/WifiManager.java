package android.net.wifi;
public class WifiManager{
 public void startLocalOnlyHotspot(LocalOnlyHotspotCallback c, android.os.Handler h){}
 public static class LocalOnlyHotspotReservation implements AutoCloseable{public WifiConfiguration getWifiConfiguration(){return null;} public void close(){}}
 public static class LocalOnlyHotspotCallback{public void onStarted(LocalOnlyHotspotReservation r){} public void onStopped(){} public void onFailed(int reason){}}
 public WifiLock createWifiLock(int m,String t){return null;} public class WifiLock{public void setReferenceCounted(boolean b){} public void acquire(){} public void release(){} public boolean isHeld(){return false;}}
 public MulticastLock createMulticastLock(String t){return null;} public class MulticastLock{public void setReferenceCounted(boolean b){} public void acquire(){} public void release(){} public boolean isHeld(){return false;}}
}