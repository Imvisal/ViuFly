package app.viufly;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.service.quicksettings.TileService;
import android.widget.Toast;
import java.security.GeneralSecurityException;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.TimeUnit;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

public class SyncService extends Service {
    private static final String SERVER = "https://viufly.vercel.app/api/ws";
    private static final String CHANNEL = "sync";
    private static final int MAX_CHARS = 20000;
    private static volatile SyncService instance;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final OkHttpClient client = new OkHttpClient.Builder().pingInterval(30, TimeUnit.SECONDS).build();
    private final Runnable reconnect = this::connect;
    private WebSocket socket;
    private volatile boolean online;
    private String pending;

    static boolean isRunning() {
        return instance != null;
    }

    static boolean isOnline() {
        return instance != null && instance.online;
    }

    // In memory only; synced text is never written to disk.
    private static final List<String> HISTORY = new CopyOnWriteArrayList<>();

    static List<String> history() {
        return HISTORY;
    }

    static void clearHistory() {
        HISTORY.clear();
    }

    private static void remember(String text) {
        HISTORY.add(0, text);
        while (HISTORY.size() > 10) HISTORY.remove(HISTORY.size() - 1);
    }

    static String secret(Context c) {
        return c.getSharedPreferences("viufly", MODE_PRIVATE).getString("secret", "");
    }

    /** Sends now, or queues until the connection is up. */
    static void send(Context c, String text) {
        if (instance == null) {
            toast(c, "Turn ViuFly on first");
        } else if (text == null || text.isEmpty() || text.length() > MAX_CHARS) {
            toast(c, "Nothing to send, or text is too long");
        } else {
            instance.pending = text;
            toast(c, instance.flush() ? "Sent to PC" : "Will send when connected");
        }
    }

    private static void toast(Context c, String message) {
        Toast.makeText(c.getApplicationContext(), message, Toast.LENGTH_SHORT).show();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "Clipboard sync", NotificationManager.IMPORTANCE_LOW));
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notification("Connecting..."), ServiceInfo.FOREGROUND_SERVICE_TYPE_REMOTE_MESSAGING);
        } else {
            startForeground(1, notification("Connecting..."));
        }
        TileService.requestListeningState(this, new ComponentName(this, SyncTile.class));
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (secret(this).isEmpty()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        main.removeCallbacks(reconnect);
        connect(); // also picks up a changed account
        return START_STICKY;
    }

    private void connect() {
        if (socket != null) socket.cancel();
        online = false;
        final String key = secret(this);
        final String url;
        try {
            url = SERVER + "?room=" + Crypto.roomId(key);
        } catch (GeneralSecurityException e) {
            stopSelf();
            return;
        }
        socket = client.newWebSocket(new Request.Builder().url(url).build(), new WebSocketListener() {
            @Override
            public void onOpen(WebSocket ws, Response response) {
                main.post(() -> {
                    if (ws != socket) return;
                    online = true;
                    update("Connected. Copy text, then tap Send.");
                    flush();
                });
            }

            @Override
            public void onMessage(WebSocket ws, String message) {
                main.post(() -> {
                    if (ws != socket) return;
                    try {
                        String text = Crypto.decrypt(key, message);
                        getSystemService(ClipboardManager.class)
                                .setPrimaryClip(ClipData.newPlainText("ViuFly", text));
                        remember(text);
                        update("Copied text from PC");
                    } catch (GeneralSecurityException | IllegalArgumentException ignored) {
                        // not encrypted with our key
                    }
                });
            }

            @Override
            public void onClosing(WebSocket ws, int code, String reason) {
                ws.close(1000, null);
                lost(ws);
            }

            @Override
            public void onFailure(WebSocket ws, Throwable t, Response response) {
                lost(ws);
            }
        });
    }

    private void lost(WebSocket ws) {
        main.post(() -> {
            if (ws != socket || instance != this) return;
            online = false;
            update("Reconnecting...");
            main.removeCallbacks(reconnect);
            main.postDelayed(reconnect, 3000);
        });
    }

    private boolean flush() {
        if (!online || pending == null) return false;
        try {
            if (!socket.send(Crypto.encrypt(secret(this), pending))) return false;
        } catch (GeneralSecurityException e) {
            return false;
        }
        remember(pending);
        pending = null;
        return true;
    }

    private PendingIntent action(String name, int code) {
        Intent intent = new Intent(this, ActionActivity.class).setAction(name)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(this, code, intent, PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification notification(String status) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_viufly)
                .setContentTitle("ViuFly is on")
                .setContentText(status)
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "Send clipboard", action(ActionActivity.SEND, 1)).build())
                .addAction(new Notification.Action.Builder(null, "Stop", action(ActionActivity.STOP, 2)).build())
                .build();
    }

    private void update(String status) {
        getSystemService(NotificationManager.class).notify(1, notification(status));
    }

    @Override
    public void onDestroy() {
        instance = null;
        main.removeCallbacksAndMessages(null);
        if (socket != null) socket.cancel();
        TileService.requestListeningState(this, new ComponentName(this, SyncTile.class));
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
