package app.viufly;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int INK = 0xFF121633, BLUE = 0xFF3446E0, TEAL = 0xFF5EEAD4, MUTED = 0xFF555B7E;
    private EditText code, address;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(20), dp(24), dp(20), dp(24));

        text(page, "ViuFly", 30, INK).setTypeface(Typeface.DEFAULT_BOLD);

        text(page, "1. Pair with your PC", 18, INK);
        code = input(page, "Code from the PC app");
        code.setText(SyncService.secret(this));
        button(page, "Save code", BLUE, Color.WHITE, () -> pair(code.getText().toString().trim()));

        text(page, "2. Clipboard sync", 18, INK);
        button(page, "Turn on", TEAL, INK, () -> {
            if (SyncService.secret(this).isEmpty()) toast("Pair first");
            else startForegroundService(new Intent(this, SyncService.class));
        });
        button(page, "Turn off", 0xFFE6E9FF, BLUE, () -> stopService(new Intent(this, SyncService.class)));
        text(page, "Copy text, then tap \"Send clipboard\" in the notification. "
                + "To get an on/off button at the top, edit Quick Settings and add the ViuFly tile.", 14, MUTED);

        text(page, "3. Send files (same Wi-Fi)", 18, INK);
        address = input(page, "Address shown on the PC, e.g. 192.168.1.5:8000");
        address.setText(getPreferences(MODE_PRIVATE).getString("address", ""));
        button(page, "Open file transfer", BLUE, Color.WHITE, this::openFiles);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xFFF3F5FB);
        scroll.setFitsSystemWindows(true);
        scroll.addView(page);
        setContentView(scroll);
        getWindow().getDecorView().setSystemUiVisibility(android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        if (state == null) handleLink(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleLink(intent);
    }

    /** QR code opened from the camera. Ask first, because any app or web page can send such a link. */
    private void handleLink(Intent intent) {
        Uri link = intent.getData();
        if (link == null || !"viufly".equals(link.getScheme())) return;
        String key = link.getQueryParameter("k");
        if (key == null) return;
        new AlertDialog.Builder(this)
                .setTitle("Pair with this PC?")
                .setMessage("Only accept if you just scanned the code on your own PC.")
                .setPositiveButton("Pair", (d, w) -> pair(key))
                .setNegativeButton("Cancel", null)
                .show();
    }

    private void pair(String key) {
        if (!key.matches("[A-Za-z0-9_-]{22}")) {
            toast("That code is not valid");
            return;
        }
        getSharedPreferences("viufly", MODE_PRIVATE).edit().putString("secret", key).apply();
        code.setText(key);
        startForegroundService(new Intent(this, SyncService.class));
        toast("Paired");
    }

    private void openFiles() {
        String url = address.getText().toString().trim().replaceFirst("^https?://", "");
        if (url.isEmpty()) {
            toast("Enter the address first");
            return;
        }
        getPreferences(MODE_PRIVATE).edit().putString("address", url).apply();
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("http://" + url)));
        } catch (ActivityNotFoundException e) {
            toast("No browser found");
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void add(LinearLayout page, android.view.View view) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(12);
        page.addView(view, params);
    }

    private TextView text(LinearLayout page, String value, int size, int colour) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(colour);
        add(page, view);
        return view;
    }

    private EditText input(LinearLayout page, String hint) {
        EditText view = new EditText(this);
        view.setHint(hint);
        view.setTextSize(14);
        view.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        add(page, view);
        return view;
    }

    private void button(LinearLayout page, String label, int background, int colour, Runnable action) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextColor(colour);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(background);
        shape.setCornerRadius(dp(14));
        view.setBackground(shape);
        view.setOnClickListener(v -> action.run());
        add(page, view);
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
