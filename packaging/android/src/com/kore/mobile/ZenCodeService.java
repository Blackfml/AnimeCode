package com.kore.mobile;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;

public class ZenCodeService extends Service {
    public static final String ACTION_STOP = "com.kore.mobile.STOP";
    private static final String CHANNEL_ID = "zencode-runtime";
    private static final int NOTIFICATION_ID = 4101;
    private static final String TAG = "ZenCodeService";

    private static volatile String status = "Abrindo o ZenCode…";

    private final Object processLock = new Object();
    private volatile Process process;
    private volatile boolean stopping;
    private volatile boolean destroyed;
    private Thread worker;
    private Thread openUrlWorker;

    public static String getStatus() {
        return status;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        try {
            createChannel();
            startForeground(NOTIFICATION_ID, buildNotification(status));
            try {
                RuntimeManager.androidOpenUrlFile(this).delete();
            } catch (Throwable ignored) {
            }
            startOpenUrlWatcher();
        } catch (Throwable error) {
            status = "Erro ao iniciar serviço: " + error;
            CrashLogger.write(this, "ZenCodeService.onCreate", error);
            stopSelf();
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopping = true;
            setStatus("Parando ZenCode...");
            stopBackend();
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (worker == null || !worker.isAlive()) {
            stopping = false;
            startOpenUrlWatcher();
            worker = new Thread(new Runnable() {
                @Override
                public void run() {
                    runBackendLoop();
                }
            }, "zencode-backend");
            worker.start();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        destroyed = true;
        stopping = true;
        stopBackend();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void startOpenUrlWatcher() {
        if (openUrlWorker != null && openUrlWorker.isAlive()) {
            return;
        }
        openUrlWorker = new Thread(new Runnable() {
            @Override
            public void run() {
                while (!destroyed) {
                    try {
                        File pending = RuntimeManager.androidOpenUrlFile(ZenCodeService.this);
                        if (pending.isFile() && pending.length() > 0) {
                            long size = pending.length();
                            if (size > 8192) {
                                pending.delete();
                            } else {
                                byte[] data = new byte[(int) size];
                                int read = 0;
                                try (FileInputStream in = new FileInputStream(pending)) {
                                    while (read < data.length) {
                                        int count = in.read(data, read, data.length - read);
                                        if (count < 0) {
                                            break;
                                        }
                                        read += count;
                                    }
                                }
                                pending.delete();
                                String url = new String(data, 0, read, "UTF-8").trim();
                                if (url.startsWith("http://") || url.startsWith("https://")) {
                                    Intent view = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                                    view.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                    try {
                                        startActivity(view);
                                    } catch (Throwable error) {
                                        Log.w(TAG, "open-url startActivity falhou: " + error);
                                    }
                                }
                            }
                        }
                    } catch (Throwable error) {
                        Log.w(TAG, "open-url falhou: " + error);
                        try {
                            Thread.sleep(500L);
                        } catch (InterruptedException ignored) {
                            break;
                        }
                    }
                    try {
                        Thread.sleep(600L);
                    } catch (InterruptedException ignored) {
                        break;
                    }
                }
            }
        }, "zencode-open-url");
        openUrlWorker.setDaemon(true);
        openUrlWorker.start();
    }

    private void runBackendLoop() {
        while (!stopping) {
            try {
                RuntimeManager.prepare(this, new RuntimeManager.Progress() {
                    @Override
                    public void update(String message) {
                        setStatus(message);
                    }
                });
                if (stopping) {
                    break;
                }
                setStatus("Iniciando o ambiente…");
                ProcessBuilder builder = new ProcessBuilder(RuntimeManager.buildArgv(this));
                builder.directory(RuntimeManager.zencodeDir(this));
                builder.redirectErrorStream(true);
                builder.environment().putAll(RuntimeManager.buildEnv(this));
                Process started = builder.start();
                synchronized (processLock) {
                    process = started;
                }
                startLogDrain(started);
                setStatus("ZenCode pronto");
                int code = started.waitFor();
                synchronized (processLock) {
                    if (process == started) {
                        process = null;
                    }
                }
                if (stopping) {
                    break;
                }
                Log.w(TAG, "Backend encerrou com código " + code);
                setStatus("Reconectando o ZenCode…");
                Thread.sleep(2000L);
            } catch (Throwable exc) {
                if (stopping) {
                    break;
                }
                Log.e(TAG, "Falha no backend", exc);
                CrashLogger.write(this, "ZenCodeService backend", exc);
                setStatus("Erro: " + exc);
                try {
                    Thread.sleep(3000L);
                } catch (InterruptedException ignored) {
                    break;
                }
            }
        }
    }

    private void startLogDrain(final Process target) {
        Thread drain = new Thread(new Runnable() {
            @Override
            public void run() {
                File log = RuntimeManager.logFile(ZenCodeService.this);
                File parent = log.getParentFile();
                if (parent != null) {
                    parent.mkdirs();
                }
                try (InputStream in = target.getInputStream();
                     OutputStream out = new FileOutputStream(log, true)) {
                    byte[] buffer = new byte[8192];
                    int read;
                    while ((read = in.read(buffer)) > 0) {
                        out.write(buffer, 0, read);
                    }
                } catch (Exception ignored) {
                }
            }
        }, "zencode-log");
        drain.setDaemon(true);
        drain.start();
    }

    private void stopBackend() {
        Process current;
        synchronized (processLock) {
            current = process;
            process = null;
        }
        if (current == null) {
            return;
        }
        int pid = -1;
        try {
            java.lang.reflect.Field field = current.getClass().getDeclaredField("pid");
            field.setAccessible(true);
            pid = field.getInt(current);
        } catch (Exception ignored) {
        }
        if (pid > 0) {
            sendSignal("-TERM", pid);
        } else {
            current.destroy();
        }
        long deadline = System.currentTimeMillis() + 12000L;
        while (System.currentTimeMillis() < deadline) {
            try {
                current.exitValue();
                return;
            } catch (IllegalThreadStateException alive) {
                try {
                    Thread.sleep(150L);
                } catch (InterruptedException ignored) {
                    break;
                }
            }
        }
        if (pid > 0) {
            sendSignal("-KILL", pid);
        }
        current.destroy();
    }

    private void sendSignal(String signal, int pid) {
        try {
            Process kill = new ProcessBuilder("/system/bin/kill", signal, String.valueOf(pid))
                    .redirectErrorStream(true).start();
            kill.waitFor();
        } catch (Exception ignored) {
        }
    }

    private void setStatus(String message) {
        status = message;
        try {
            NotificationManager manager =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.notify(NOTIFICATION_ID, buildNotification(message));
            }
        } catch (Exception ignored) {
        }
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationManager manager =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                NotificationChannel channel = new NotificationChannel(
                        CHANNEL_ID, "ZenCode", NotificationManager.IMPORTANCE_LOW);
                channel.setShowBadge(false);
                manager.createNotificationChannel(channel);
            }
        }
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        PendingIntent contentIntent = PendingIntent.getActivity(this, 1, openIntent, flags);

        Intent stopIntent = new Intent(this, ZenCodeService.class);
        stopIntent.setAction(ACTION_STOP);
        PendingIntent stopPending = PendingIntent.getService(this, 2, stopIntent, flags);

        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        builder.setContentTitle("ZenCode")
                .setContentText(text)
                .setSmallIcon(R.drawable.ic_stat_zencode)
                .setLargeIcon(BitmapFactory.decodeResource(getResources(), R.drawable.ic_launcher_zencode))
                .setColor(Color.rgb(91, 231, 242))
                .setOngoing(true)
                .setContentIntent(contentIntent)
                .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Parar", stopPending);
        return builder.build();
    }
}
