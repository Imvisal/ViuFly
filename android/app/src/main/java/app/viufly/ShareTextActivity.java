package app.viufly;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/** "Send to ViuFly" in the text selection menu and the share sheet. */
public class ShareTextActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        CharSequence text = getIntent().getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
        if (text == null) text = getIntent().getCharSequenceExtra(Intent.EXTRA_TEXT);
        SyncService.send(this, text == null ? null : text.toString());
        finish();
    }
}
