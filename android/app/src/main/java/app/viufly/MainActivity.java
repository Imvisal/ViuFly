package app.viufly;

import android.Manifest;
import android.app.Activity;
import android.app.StatusBarManager;
import android.content.ComponentName;
import android.graphics.drawable.Icon;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;
import java.security.GeneralSecurityException;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Shows assets/ui.html. Only that bundled page can reach the bridge. */
public class MainActivity extends Activity {
    private WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return true; // never navigate away from the bundled page
            }
        });
        web.addJavascriptInterface(new Bridge(), "App");
        web.loadUrl("file:///android_asset/ui.html");

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFF171A45);
        root.setFitsSystemWindows(true);
        root.addView(web);
        setContentView(root);

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    private SharedPreferences prefs() {
        return getSharedPreferences("viufly", MODE_PRIVATE);
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    @android.annotation.TargetApi(33)
    private void addTile(Class<?> tile, String label, Runnable next) {
        getSystemService(StatusBarManager.class).requestAddTileService(new ComponentName(this, tile), label,
                Icon.createWithResource(this, R.drawable.ic_viufly), getMainExecutor(), result -> next.run());
    }

    private class Bridge {
        @JavascriptInterface
        public String state() throws JSONException {
            String secret = SyncService.secret(MainActivity.this);
            return new JSONObject()
                    .put("email", secret.isEmpty() ? "" : prefs().getString("email", ""))
                    .put("on", SyncService.isRunning())
                    .put("online", SyncService.isOnline())
                    .put("address", prefs().getString("address", ""))
                    .put("history", new JSONArray(SyncService.history()))
                    .toString();
        }

        @JavascriptInterface
        public void login(String email, String password) {
            String name = email.trim().toLowerCase(java.util.Locale.ROOT);
            if (!name.contains("@") || password.length() < 10) {
                fail("Enter an email and a password of at least 10 characters.");
                return;
            }
            new Thread(() -> {
                try {
                    String secret = Crypto.deriveSecret(name, password);
                    runOnUiThread(() -> {
                        prefs().edit().putString("email", name).putString("secret", secret).apply();
                        startForegroundService(new Intent(MainActivity.this, SyncService.class));
                    });
                } catch (GeneralSecurityException e) {
                    runOnUiThread(() -> fail("Sign in failed on this phone."));
                }
            }).start();
        }

        private void fail(String message) {
            runOnUiThread(() -> web.evaluateJavascript("failed(" + JSONObject.quote(message) + ")", null));
        }

        @JavascriptInterface
        public void logout() {
            // commit first so the page sees the signed-out state immediately
            prefs().edit().remove("email").remove("secret").commit();
            runOnUiThread(() -> {
                stopService(new Intent(MainActivity.this, SyncService.class));
                SyncService.clearHistory();
            });
        }

        @JavascriptInterface
        public void toggle() {
            runOnUiThread(() -> {
                Intent service = new Intent(MainActivity.this, SyncService.class);
                if (SyncService.isRunning()) stopService(service);
                else startForegroundService(service);
            });
        }

        /** Android 13+ can offer to add the tiles; older phones add them by editing Quick Settings. */
        @JavascriptInterface
        public void addTiles() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT < 33) {
                    toast("Pull down the top panel, tap edit, then drag the ViuFly buttons up");
                    return;
                }
                addTile(SyncTile.class, "ViuFly", () -> addTile(SendTile.class, "ViuFly Send", () -> { }));
            });
        }

        @JavascriptInterface
        public void sendClipboard() {
            runOnUiThread(() -> {
                ClipData clip = getSystemService(ClipboardManager.class).getPrimaryClip();
                CharSequence text = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).getText();
                SyncService.send(MainActivity.this, text == null ? null : text.toString());
            });
        }

        @JavascriptInterface
        public void openFiles(String address) {
            runOnUiThread(() -> {
                String url = address.trim().replaceFirst("^https?://", "");
                if (url.isEmpty()) {
                    toast("Enter the address first");
                    return;
                }
                prefs().edit().putString("address", url).apply();
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("http://" + url)));
                } catch (ActivityNotFoundException e) {
                    toast("No browser found");
                }
            });
        }
    }
}
