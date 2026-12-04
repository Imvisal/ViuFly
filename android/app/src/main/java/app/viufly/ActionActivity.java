package app.viufly;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.widget.Toast;

public class ActionActivity extends Activity {
    static final String SEND = "app.viufly.SEND";
    static final String STOP = "app.viufly.STOP";
    static final String TOGGLE = "app.viufly.TOGGLE";
    private boolean done;

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus || done) return;
        done = true;
        String action = getIntent().getAction();
        Intent service = new Intent(this, SyncService.class);
        if (SEND.equals(action)) {
            ClipData clip = getSystemService(ClipboardManager.class).getPrimaryClip();
            CharSequence text = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).getText();
            SyncService.send(this, text == null ? null : text.toString());
        } else if (STOP.equals(action) || SyncService.isRunning()) {
            stopService(service);
        } else if (SyncService.secret(this).isEmpty()) {
            Toast.makeText(this, "Pair with your PC first", Toast.LENGTH_SHORT).show();
            startActivity(new Intent(this, MainActivity.class));
        } else {
            startForegroundService(service);
        }
        finish();
    }
}
