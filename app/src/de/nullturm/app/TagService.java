package de.nullturm.app;
import android.nfc.cardemulation.HostApduService;
import android.os.Bundle;
public class TagService extends HostApduService {
  private final TagCard card = new TagCard();
  @Override public byte[] processCommandApdu(byte[] a, Bundle b) { return card.apdu(a); }
  @Override public void onDeactivated(int r) { card.reset(); }
}
