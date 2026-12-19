package com.kore.mobile;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.ContentValues;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Color;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.RandomAccessFile;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class MainActivity extends Activity {
    private static final int FILE_CHOOSER_REQUEST = 1001;
    private static final int STORAGE_PERMISSION_REQUEST = 1002;
    private static final long STARTUP_HINT_DELAY_MS = 45000L;
    private static final long PAGE_LOAD_TIMEOUT_MS = 15000L;
    private static final long PROXY_RECHECK_DELAY_MS = 300L;
    private static final String TAG = "ZenCode";

    private WebView webView;
    private FrameLayout overlay;
    private SplashView splashView;
    private TextView statusView;
    private Button retryButton;
    private Button diagButton;
    private ValueCallback<Uri[]> filePathCallback;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile boolean alive = true;
    private boolean loadingPage = false;
    private boolean loadFailed = false;
    private boolean pageShown = false;
    private volatile boolean proxyReady = false;
    private volatile boolean proxyChecking = false;
    private volatile boolean opencodeReady = false;
    private final Object blobDownloadLock = new Object();
    private OutputStream blobDownloadOut;
    private Uri blobDownloadUri;
    private File blobDownloadFile;
    private String blobDownloadName;
    private String blobDownloadMime;
    private long blobDownloadBytes = 0L;
    private long pollStartedAt = 0L;
    private long tokenSeenAt = 0L;
    private long lastProxyDiagAt = 0L;
    private int loadAttempt = 0;
    private long loadStartedAt = 0L;
    private int consecutiveFailures = 0;
    private String lastError = "";
    private String lastLoadedUrl = "";
    private final StringBuilder diag = new StringBuilder();
    private final Object diagLock = new Object();
    private boolean storageGrantedAtStart = false;
    private boolean storageDialogShown = false;
    private volatile String updateStatus = "Nenhuma atualização em andamento.";
    private long pendingUpdateId = -1L;
    private String pendingUpdateSha = "";
    private String pendingUpdateVersion = "";
    private Uri pendingInstallUri = null;
    private boolean pendingInstallAsked = false;
    private BroadcastReceiver updateReceiver = null;
    private String overlayMessage = "";

    private final Runnable loadWatchdog = new Runnable() {
        @Override
        public void run() {
            if (!alive || pageShown || !loadingPage) {
                return;
            }
            if (System.currentTimeMillis() - loadStartedAt >= PAGE_LOAD_TIMEOUT_MS) {
                diag("page load timeout attempt=" + loadAttempt + " url=" + stripQuery(lastLoadedUrl));
                handleLoadFailure("tempo esgotado ao carregar a página");
            } else {
                handler.postDelayed(this, 1000L);
            }
        }
    };

    private final Runnable pollRunnable = new Runnable() {
        @Override
        public void run() {
            if (!alive || pageShown) {
                return;
            }
            if (loadingPage) {
                setOverlay(connectingText());
                handler.removeCallbacks(pollRunnable);
                handler.postDelayed(pollRunnable, 250L);
                return;
            }
            if (pollStartedAt == 0L) {
                pollStartedAt = System.currentTimeMillis();
            }
            String token = RuntimeManager.readToken(MainActivity.this);
            if (token != null) {
                long now = System.currentTimeMillis();
                if (tokenSeenAt == 0L) {
                    tokenSeenAt = now;
                    diag("access token ready (len=" + token.length() + ")");
                }
                if (now - tokenSeenAt < 250L) {
                    setOverlay(connectingText());
                    handler.postDelayed(this, 100L);
                    return;
                }
                if (!proxyReady) {
                    setOverlay(connectingText());
                    if (!proxyChecking) {
                        proxyChecking = true;
                        new Thread(new Runnable() {
                            @Override
                            public void run() {
                                final boolean up = RuntimeManager.isOpencodeReady();
                                final boolean proxyUp = up || RuntimeManager.isProxyUp();
                                handler.post(new Runnable() {
                                    @Override
                                    public void run() {
                                        proxyChecking = false;
                                        if (!alive || pageShown) {
                                            return;
                                        }
                                        opencodeReady = up;
                                        if (up) {
                                            proxyReady = true;
                                            diag("opencode ready on port " + RuntimeManager.OPENCODE_PORT);
                                            handler.removeCallbacks(pollRunnable);
                                            handler.postDelayed(pollRunnable, 150L);
                                        } else {
                                            long now = System.currentTimeMillis();
                                            if (now - lastProxyDiagAt > 5000L) {
                                                lastProxyDiagAt = now;
                                                diag("opencode not ready yet (proxy="
                                                        + proxyUp + ")");
                                            }
                                            handler.postDelayed(pollRunnable, PROXY_RECHECK_DELAY_MS);
                                        }
                                    }
                                });
                            }
                        }, "zencode-proxy-check").start();
                    } else {
                        handler.postDelayed(this, 150L);
                    }
                    return;
                }
                setOverlay(connectingText());
                String url = "http://127.0.0.1:" + RuntimeManager.MOBILE_PORT
                        + "/__zencode/login?t=" + Uri.encode(token);
                loadAttempt++;
                lastLoadedUrl = url;
                lastError = "";
                loadFailed = false;
                loadingPage = true;
                loadStartedAt = System.currentTimeMillis();
                diag("loading login url attempt=" + loadAttempt);
                handler.removeCallbacks(loadWatchdog);
                handler.postDelayed(loadWatchdog, PAGE_LOAD_TIMEOUT_MS + 1000L);
                webView.loadUrl(url);
                return;
            }
            String status = ZenCodeService.getStatus();
            String visibleStatus = "";
            if (status != null && (status.startsWith("Preparando")
                    || status.startsWith("Ajustando") || status.startsWith("Extraindo")
                    || status.startsWith("Erro") || status.contains("encerrou")
                    || status.contains("Falha"))) {
                visibleStatus = status;
            }
            setOverlay(visibleStatus);
            if (System.currentTimeMillis() - pollStartedAt > STARTUP_HINT_DELAY_MS) {
                retryButton.setVisibility(View.VISIBLE);
                diagButton.setVisibility(View.VISIBLE);
                setOverlay("ZenCode ainda está iniciando. Aguarde ou tente novamente.");
            }
            handler.postDelayed(this, 250L);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            diag("MainActivity.onCreate");
            startZenCodeService();
            buildUi(savedInstanceState);
            registerUpdateReceiver();
            storageGrantedAtStart = hasStorageAccess();
            diag("storage access=" + storageGrantedAtStart);
            if (!storageGrantedAtStart) {
                maybeRequestStorageAccess();
            }
        } catch (Throwable error) {
            CrashLogger.write(this, "MainActivity.onCreate", error);
            showFatal(error);
        }
    }

    private void showFatal(Throwable error) {
        StringWriter trace = new StringWriter();
        error.printStackTrace(new PrintWriter(trace));
        TextView view = new TextView(this);
        view.setBackgroundColor(Color.rgb(15, 17, 21));
        view.setTextColor(Color.rgb(255, 120, 120));
        view.setTextSize(12f);
        view.setPadding(32, 64, 32, 32);
        view.setText("ZenCode falhou ao iniciar:\n\n" + trace.toString());
        setContentView(view);
    }

    private void buildUi(Bundle savedInstanceState) {
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        Window window = getWindow();
        window.setStatusBarColor(Color.rgb(15, 17, 21));
        window.setNavigationBarColor(Color.rgb(15, 17, 21));

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(15, 17, 21));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(15, 17, 21));
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        webView.setVisibility(View.INVISIBLE);
        configureWebView();
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        overlay = new FrameLayout(this);
        overlay.setBackgroundColor(Color.rgb(15, 17, 21));

        splashView = new SplashView(this);
        overlay.addView(splashView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        statusView = new TextView(this);
        statusView.setTextColor(Color.rgb(152, 162, 179));
        statusView.setTextSize(13f);
        statusView.setGravity(Gravity.CENTER);
        statusView.setVisibility(View.GONE);
        FrameLayout.LayoutParams statusParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        statusParams.setMargins(40, 0, 40, 110);
        overlay.addView(statusView, statusParams);

        LinearLayout buttonBar = new LinearLayout(this);
        buttonBar.setOrientation(LinearLayout.HORIZONTAL);
        buttonBar.setGravity(Gravity.CENTER);

        retryButton = new Button(this);
        retryButton.setText("Tentar novamente");
        retryButton.setVisibility(View.GONE);
        retryButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                retry();
            }
        });
        buttonBar.addView(retryButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        diagButton = new Button(this);
        diagButton.setText("Salvar diagnóstico");
        diagButton.setVisibility(View.GONE);
        diagButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                saveDiagnostics();
            }
        });
        buttonBar.addView(diagButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        FrameLayout.LayoutParams buttonParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        buttonParams.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        buttonParams.setMargins(24, 0, 24, 42);
        overlay.addView(buttonBar, buttonParams);

        root.addView(overlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        handler.post(pollRunnable);
    }

    private void configureWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setTextZoom(100);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setUserAgentString(settings.getUserAgentString() + " ZenCode/1.0");

        webView.addJavascriptInterface(new UpdateBridge(), "ZenCodeNative");
        webView.setDownloadListener(new android.webkit.DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition,
                    String mimetype, long contentLength) {
                if (url == null) {
                    return;
                }
                boolean local = url.startsWith("http://127.0.0.1") || url.startsWith("http://localhost");
                if (!local) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    } catch (Throwable ignored) {
                    }
                    return;
                }
                String filename = Uri.parse(url).getQueryParameter("name");
                if (filename == null || filename.trim().isEmpty()) {
                    filename = android.webkit.URLUtil.guessFileName(url, contentDisposition, mimetype);
                }
                filename = filename.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
                if (filename.isEmpty() || ".".equals(filename) || "..".equals(filename)) {
                    filename = "zencode-download";
                }
                try {
                    DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                    if (dm == null) {
                        Toast.makeText(MainActivity.this, "Gerenciador de downloads indisponível.",
                                Toast.LENGTH_SHORT).show();
                        return;
                    }
                    DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
                    if (mimetype != null && !mimetype.isEmpty()) {
                        request.setMimeType(mimetype);
                    }
                    if (userAgent != null && !userAgent.isEmpty()) {
                        request.addRequestHeader("User-Agent", userAgent);
                    }
                    request.setNotificationVisibility(
                            DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename);
                    dm.enqueue(request);
                    Toast.makeText(MainActivity.this, "Baixando " + filename + "…",
                            Toast.LENGTH_SHORT).show();
                } catch (Throwable exc) {
                    Toast.makeText(MainActivity.this, "Não foi possível iniciar o download.",
                            Toast.LENGTH_SHORT).show();
                }
            }
        });

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            cookies.setAcceptThirdPartyCookies(webView, true);
        }

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                try {
                    startActivityForResult(Intent.createChooser(intent, "Escolher arquivo"),
                            FILE_CHOOSER_REQUEST);
                } catch (ActivityNotFoundException exc) {
                    filePathCallback = null;
                    return false;
                }
                return true;
            }
        });

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String host = uri.getHost();
                if ("127.0.0.1".equals(host) || "localhost".equals(host)) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (ActivityNotFoundException ignored) {
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (!loadingPage || loadFailed || !isLocalUrl(url)) {
                    return;
                }
                final int attempt = loadAttempt;
                final String finishedUrl = url;
                diag("onPageFinished attempt=" + attempt + " url=" + stripQuery(finishedUrl));
                handler.postDelayed(new Runnable() {
                    @Override
                    public void run() {
                        if (!alive || pageShown || !loadingPage || loadFailed
                                || attempt != loadAttempt) {
                            return;
                        }
                        handler.removeCallbacks(loadWatchdog);
                        CookieManager.getInstance().flush();
                        pageShown = true;
                        loadingPage = false;
                        consecutiveFailures = 0;
                        lastError = "";
                        retryButton.setVisibility(View.GONE);
                        diagButton.setVisibility(View.GONE);
                        webView.setVisibility(View.VISIBLE);
                        webView.setAlpha(0f);
                        webView.animate().alpha(1f).setDuration(260L).start();
                        overlay.animate().alpha(0f).setDuration(320L).withEndAction(new Runnable() {
                            @Override
                            public void run() {
                                if (!alive || !pageShown) {
                                    return;
                                }
                                overlay.setVisibility(View.GONE);
                                overlay.setAlpha(1f);
                            }
                        }).start();
                        diag("page shown attempt=" + attempt);
                    }
                }, 150L);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    String detail = error != null && error.getDescription() != null
                            ? error.getDescription().toString() : "desconhecido";
                    handleLoadFailure("erro de rede: " + detail);
                }
            }

            @Override
            public void onReceivedHttpError(WebView view, WebResourceRequest request,
                    WebResourceResponse errorResponse) {
                if (request.isForMainFrame() && errorResponse != null
                        && errorResponse.getStatusCode() >= 400) {
                    int code = errorResponse.getStatusCode();
                    String suffix = (code == 401 || code == 403) ? " (token rejeitado)" : "";
                    handleLoadFailure("HTTP " + code + suffix);
                }
            }
        });
    }

    private boolean isLocalUrl(String url) {
        if (url == null) {
            return false;
        }
        String prefix = "http://127.0.0.1:" + RuntimeManager.MOBILE_PORT;
        String alt = "http://localhost:" + RuntimeManager.MOBILE_PORT;
        return url.startsWith(prefix) || url.startsWith(alt);
    }

    private void handleLoadFailure(String reason) {
        lastError = reason == null ? "erro desconhecido" : reason;
        consecutiveFailures++;
        loadingPage = false;
        loadFailed = true;
        pageShown = false;
        handler.removeCallbacks(loadWatchdog);
        if (webView != null) {
            webView.stopLoading();
            webView.setVisibility(View.INVISIBLE);
        }
        diag("load failure #" + consecutiveFailures + ": " + lastError);
        if (consecutiveFailures >= 3) {
            retryButton.setVisibility(View.VISIBLE);
            diagButton.setVisibility(View.VISIBLE);
        }
        resetPoll(connectingText());
    }

    private String connectingText() {
        if (consecutiveFailures >= 2 && lastError != null && !lastError.isEmpty()) {
            return "Falha ao conectar: " + lastError + ". Tentando novamente…";
        }
        return "";
    }

    private void startZenCodeService() {
        Intent service = new Intent(this, ZenCodeService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(service);
        } else {
            startService(service);
        }
    }

    private void setOverlay(String message) {
        String text = message == null ? "" : message.trim();
        if (text.equals(overlayMessage)) {
            return;
        }
        overlayMessage = text;
        if (text.isEmpty()) {
            statusView.setText("");
            statusView.setVisibility(View.GONE);
            return;
        }
        statusView.setText(text);
        statusView.setVisibility(View.VISIBLE);
    }

    private void resetPoll(String message) {
        handler.removeCallbacks(pollRunnable);
        handler.removeCallbacks(loadWatchdog);
        proxyReady = false;
        proxyChecking = false;
        opencodeReady = false;
        pollStartedAt = System.currentTimeMillis();
        tokenSeenAt = 0L;
        setOverlay(message);
        overlay.animate().cancel();
        webView.animate().cancel();
        webView.setVisibility(View.INVISIBLE);
        webView.setAlpha(1f);
        overlay.setVisibility(View.VISIBLE);
        overlay.setAlpha(1f);
        handler.postDelayed(pollRunnable, 250L);
    }

    private void retry() {
        diag("retry requested");
        retryButton.setVisibility(View.GONE);
        diagButton.setVisibility(View.GONE);
        pollStartedAt = 0L;
        tokenSeenAt = 0L;
        pageShown = false;
        loadingPage = false;
        loadFailed = false;
        proxyReady = false;
        proxyChecking = false;
        consecutiveFailures = 0;
        lastError = "";
        lastLoadedUrl = "";
        startZenCodeService();
        resetPoll("");
    }

    private void diag(String message) {
        String line = new SimpleDateFormat("HH:mm:ss.SSS", Locale.US).format(new Date())
                + " " + message;
        Log.i(TAG, message);
        synchronized (diagLock) {
            if (diag.length() > 24000) {
                diag.delete(0, diag.length() - 16000);
            }
            diag.append(line).append('\n');
        }
    }

    private void saveDiagnostics() {
        diag("saving diagnostics requested");
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String report = buildReport();
                CrashLogger.publish(MainActivity.this, "ZenCode-debug.txt", "text/plain", report);
                handler.post(new Runnable() {
                    @Override
                    public void run() {
                        Toast.makeText(MainActivity.this,
                                "Diagnóstico salvo em Download/ZenCode-debug.txt",
                                Toast.LENGTH_LONG).show();
                    }
                });
            }
        }, "zencode-diag").start();
    }

    private String buildReport() {
        StringBuilder out = new StringBuilder();
        out.append("ZenCode Mobile diagnostics\n");
        out.append("Time: ").append(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
                .format(new Date())).append('\n');
        out.append("Android: ").append(Build.VERSION.RELEASE).append(" (SDK ")
                .append(Build.VERSION.SDK_INT).append(")\n");
        out.append("Device: ").append(Build.MANUFACTURER).append(' ')
                .append(Build.MODEL).append('\n');
        try {
            android.content.pm.PackageInfo info = getPackageManager()
                    .getPackageInfo(getPackageName(), 0);
            out.append("Version: ").append(info.versionName).append(" (")
                    .append(info.versionCode).append(")\n");
        } catch (Throwable ignored) {
        }
        File tokenFile = RuntimeManager.tokenFile(this);
        out.append("Token file: ").append(tokenFile.getAbsolutePath())
                .append(" exists=").append(tokenFile.isFile())
                .append(" size=").append(tokenFile.length()).append('\n');
        out.append("Proxy up: ").append(RuntimeManager.isProxyUp())
                .append(" | OpenCode ready: ").append(opencodeReady).append('\n');
        out.append("Service status: ").append(ZenCodeService.getStatus()).append('\n');
        out.append("State: pageShown=").append(pageShown)
                .append(" loadingPage=").append(loadingPage)
                .append(" loadFailed=").append(loadFailed)
                .append(" failures=").append(consecutiveFailures)
                .append(" attempt=").append(loadAttempt).append('\n');
        out.append("Last URL: ").append(stripQuery(lastLoadedUrl)).append('\n');
        out.append("Last error: ").append(lastError).append('\n');
        out.append("--- events ---\n");
        synchronized (diagLock) {
            out.append(diag);
        }
        out.append("--- app.log tail ---\n");
        out.append(sanitize(readLogTail(RuntimeManager.logFile(this), 8192)));
        out.append('\n');
        return out.toString();
    }

    private static String stripQuery(String url) {
        if (url == null) {
            return "";
        }
        int idx = url.indexOf('?');
        return idx >= 0 ? url.substring(0, idx) : url;
    }

    private static String readLogTail(File file, int maxBytes) {
        if (file == null || !file.isFile()) {
            return "(sem log)\n";
        }
        try (RandomAccessFile raf = new RandomAccessFile(file, "r")) {
            long length = raf.length();
            long start = Math.max(0L, length - maxBytes);
            raf.seek(start);
            byte[] buffer = new byte[(int) (length - start)];
            raf.readFully(buffer);
            return new String(buffer, StandardCharsets.UTF_8);
        } catch (Throwable error) {
            return "(falha ao ler log: " + error + ")\n";
        }
    }

    private static String sanitize(String text) {
        if (text == null) {
            return "";
        }
        String value = text;
        value = value.replaceAll("([?&]t=)[^&\\s\"']+", "$1***");
        value = value.replaceAll("(?i)(Bearer\\s+)[A-Za-z0-9._~+/=-]+", "$1***");
        value = value.replaceAll(
                "(?i)((?:token|password|api[_-]?key|authorization)[\"'\\s:=]+)[A-Za-z0-9._~+/=-]{12,}",
                "$1***");
        return value;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_REQUEST) {
            if (filePathCallback != null) {
                Uri result = null;
                if (resultCode == RESULT_OK && data != null) {
                    result = data.getData();
                }
                filePathCallback.onReceiveValue(result == null ? null : new Uri[] { result });
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }


    private boolean hasStorageAccess() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void maybeRequestStorageAccess() {
        if (storageDialogShown || hasStorageAccess()) {
            return;
        }
        storageDialogShown = true;
        new AlertDialog.Builder(this)
                .setTitle("Acesso à memória interna")
                .setMessage("O ZenCode precisa de acesso à memória do celular para criar, abrir e salvar arquivos e pastas em /storage/emulated/0 (Download, Documentos, Imagens etc.).")
                .setPositiveButton("Permitir", new android.content.DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(android.content.DialogInterface dialog, int which) {
                        requestStoragePermission();
                    }
                })
                .setNegativeButton("Agora não", null)
                .show();
    }

    private void requestStoragePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                intent.setData(Uri.parse("package:" + getPackageName()));
                startActivity(intent);
            } catch (Exception exc) {
                try {
                    startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                } catch (Exception ignored) {
                    Toast.makeText(this,
                            "Abra as configurações do app e permita o acesso a arquivos.",
                            Toast.LENGTH_LONG).show();
                }
            }
            return;
        }
        requestPermissions(new String[] {
                Manifest.permission.READ_EXTERNAL_STORAGE,
                Manifest.permission.WRITE_EXTERNAL_STORAGE
        }, STORAGE_PERMISSION_REQUEST);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode == STORAGE_PERMISSION_REQUEST) {
            if (hasStorageAccess()) {
                storageGrantedAtStart = true;
                Toast.makeText(this, "Acesso à memória interna concedido.",
                        Toast.LENGTH_SHORT).show();
            }
            return;
        }
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (hasStorageAccess() && !storageGrantedAtStart) {
            storageGrantedAtStart = true;
            Toast.makeText(this, "Acesso à memória interna concedido.",
                    Toast.LENGTH_SHORT).show();
        }
        alive = true;
        if (pendingInstallUri != null) {
            launchPendingInstall();
        }
        if (!pageShown) {
            handler.removeCallbacks(pollRunnable);
            handler.post(pollRunnable);
        }
    }

    @Override
    protected void onDestroy() {
        alive = false;
        handler.removeCallbacks(pollRunnable);
        handler.removeCallbacks(loadWatchdog);
        if (updateReceiver != null) {
            try {
                unregisterReceiver(updateReceiver);
            } catch (Throwable ignored) {
            }
            updateReceiver = null;
        }
        if (webView != null) {
            webView.stopLoading();
            webView.removeJavascriptInterface("ZenCodeNative");
            webView.destroy();
        }
        super.onDestroy();
    }

    private void registerUpdateReceiver() {
        if (updateReceiver != null) {
            return;
        }
        updateReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                if (intent == null || !DownloadManager.ACTION_DOWNLOAD_COMPLETE.equals(intent.getAction())) {
                    return;
                }
                final long id = intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1L);
                if (id <= 0L || id != pendingUpdateId) {
                    return;
                }
                updateStatus = "Verificando arquivo baixado…";
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        finishUpdateDownload(id);
                    }
                }, "zencode-update").start();
            }
        };
        IntentFilter filter = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(updateReceiver, filter, Context.RECEIVER_EXPORTED);
        } else {
            registerReceiver(updateReceiver, filter);
        }
    }

    private void cleanupBlobDownloadLocked(boolean success) {
        OutputStream out = blobDownloadOut;
        blobDownloadOut = null;
        if (out != null) {
            try {
                if (success) {
                    out.flush();
                }
                out.close();
            } catch (Throwable ignored) {
            }
        }
        Uri uri = blobDownloadUri;
        File file = blobDownloadFile;
        String mime = blobDownloadMime;
        blobDownloadUri = null;
        blobDownloadFile = null;
        blobDownloadName = null;
        blobDownloadMime = null;
        blobDownloadBytes = 0L;
        if (uri != null) {
            if (success && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                try {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.MediaColumns.IS_PENDING, 0);
                    getContentResolver().update(uri, values, null, null);
                } catch (Throwable ignored) {
                }
            } else if (!success) {
                try {
                    getContentResolver().delete(uri, null, null);
                } catch (Throwable ignored) {
                }
            }
        } else if (file != null) {
            if (success) {
                try {
                    MediaScannerConnection.scanFile(getApplicationContext(),
                            new String[] { file.getAbsolutePath() },
                            new String[] { mime == null ? "application/octet-stream" : mime }, null);
                } catch (Throwable ignored) {
                }
            } else {
                try {
                    file.delete();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    private class UpdateBridge {
        @JavascriptInterface
        public String beginBlobDownload(String filename, String mimeType) {
            String clean = filename == null ? "" : filename;
            clean = clean.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
            if (clean.isEmpty() || ".".equals(clean) || "..".equals(clean)) {
                clean = "zencode-download";
            }
            if (clean.length() > 140) {
                clean = clean.substring(0, 140);
            }
            String mime = mimeType == null ? "" : mimeType.trim();
            if (mime.isEmpty()) {
                mime = "application/octet-stream";
            }
            synchronized (blobDownloadLock) {
                if (blobDownloadOut != null) {
                    return "ERR:já existe um download em andamento.";
                }
                try {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        ContentValues values = new ContentValues();
                        values.put(MediaStore.MediaColumns.DISPLAY_NAME, clean);
                        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
                        values.put(MediaStore.MediaColumns.IS_PENDING, 1);
                        Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                        if (uri == null) {
                            return "ERR:não foi possível criar o arquivo em Downloads.";
                        }
                        OutputStream out = getContentResolver().openOutputStream(uri);
                        if (out == null) {
                            try {
                                getContentResolver().delete(uri, null, null);
                            } catch (Throwable ignored) {
                            }
                            return "ERR:não foi possível abrir o arquivo em Downloads.";
                        }
                        blobDownloadUri = uri;
                        blobDownloadFile = null;
                        blobDownloadOut = out;
                    } else {
                        File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
                        if (!dir.exists() && !dir.mkdirs()) {
                            return "ERR:não foi possível acessar Downloads.";
                        }
                        File file = new File(dir, clean);
                        blobDownloadFile = file;
                        blobDownloadUri = null;
                        blobDownloadOut = new FileOutputStream(file);
                    }
                    blobDownloadName = clean;
                    blobDownloadMime = mime;
                    blobDownloadBytes = 0L;
                    return "OK:" + clean;
                } catch (Throwable error) {
                    cleanupBlobDownloadLocked(false);
                    return "ERR:" + error.getMessage();
                }
            }
        }

        @JavascriptInterface
        public String appendBlobChunk(String base64Chunk) {
            synchronized (blobDownloadLock) {
                if (blobDownloadOut == null) {
                    return "ERR:nenhum download ativo.";
                }
                try {
                    byte[] raw = Base64.decode(base64Chunk == null ? "" : base64Chunk, Base64.DEFAULT);
                    blobDownloadOut.write(raw);
                    blobDownloadBytes += raw.length;
                    return "OK:" + blobDownloadBytes;
                } catch (Throwable error) {
                    cleanupBlobDownloadLocked(false);
                    return "ERR:" + error.getMessage();
                }
            }
        }

        @JavascriptInterface
        public String finishBlobDownload() {
            synchronized (blobDownloadLock) {
                if (blobDownloadOut == null) {
                    return "ERR:nenhum download ativo.";
                }
                String name = blobDownloadName;
                long bytes = blobDownloadBytes;
                cleanupBlobDownloadLocked(true);
                return "OK:" + name + ":" + bytes;
            }
        }

        @JavascriptInterface
        public String cancelBlobDownload() {
            synchronized (blobDownloadLock) {
                cleanupBlobDownloadLocked(false);
                return "OK";
            }
        }

        @JavascriptInterface
        public String downloadUpdate(String url, String version, String sha256) {
            if (url == null || !(url.startsWith("https://") || url.startsWith("http://"))
                    || url.length() > 2048) {
                return "URL de atualização inválida.";
            }
            if (pendingUpdateId > 0L) {
                return "Já existe uma atualização sendo baixada.";
            }
            String cleanVersion = version == null ? "" : version.replaceAll("[^A-Za-z0-9._-]", "");
            if (cleanVersion.isEmpty()) {
                cleanVersion = "update";
            }
            String filename = "ZenCode-" + cleanVersion + ".apk";
            try {
                File existing = new File(
                        Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),
                        filename);
                if (existing.exists()) {
                    boolean removed = false;
                    try {
                        removed = existing.delete();
                    } catch (Throwable ignored) {
                    }
                    if (!removed) {
                        filename = "ZenCode-" + cleanVersion + "-"
                                + System.currentTimeMillis() + ".apk";
                    }
                }
                DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
                if (dm == null) {
                    updateStatus = "Gerenciador de downloads indisponível.";
                    return updateStatus;
                }
                DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
                request.setTitle("ZenCode " + cleanVersion);
                request.setDescription("Baixando atualização do ZenCode…");
                request.setNotificationVisibility(
                        DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                request.setMimeType("application/vnd.android.package-archive");
                request.setDestinationInExternalPublicDir(
                        Environment.DIRECTORY_DOWNLOADS, filename);
                pendingUpdateVersion = cleanVersion;
                pendingUpdateSha = sha256 == null ? "" : sha256.trim().toLowerCase(Locale.US);
                pendingUpdateId = dm.enqueue(request);
                updateStatus = "Baixando ZenCode " + cleanVersion + "…";
                return "Download iniciado: " + filename;
            } catch (Throwable error) {
                updateStatus = "Falha ao iniciar download: " + error;
                return updateStatus;
            }
        }

        @JavascriptInterface
        public String getUpdateStatus() {
            return updateStatus;
        }
    }

    private void finishUpdateDownload(long id) {
        DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
        if (dm == null) {
            updateStatus = "Gerenciador de downloads indisponível.";
            pendingUpdateId = -1L;
            return;
        }
        int status = DownloadManager.STATUS_FAILED;
        int reason = 0;
        try (Cursor cursor = dm.query(new DownloadManager.Query().setFilterById(id))) {
            if (cursor != null && cursor.moveToFirst()) {
                status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
                reason = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON));
            }
        } catch (Throwable ignored) {
        }
        if (status != DownloadManager.STATUS_SUCCESSFUL) {
            updateStatus = "Download falhou (código " + reason + ").";
            pendingUpdateId = -1L;
            return;
        }
        Uri uri = dm.getUriForDownloadedFile(id);
        if (uri == null) {
            updateStatus = "Arquivo baixado, mas não foi possível abrir o instalador.";
            pendingUpdateId = -1L;
            return;
        }
        if (!pendingUpdateSha.isEmpty()) {
            String actual = sha256OfUri(uri);
            if (!actual.equalsIgnoreCase(pendingUpdateSha)) {
                updateStatus = "Checksum inválido: download corrompido ou adulterado.";
                pendingUpdateId = -1L;
                return;
            }
        }
        pendingInstallUri = uri;
        pendingInstallAsked = false;
        pendingUpdateId = -1L;
        handler.post(new Runnable() {
            @Override
            public void run() {
                launchPendingInstall();
            }
        });
    }

    private String sha256OfUri(Uri uri) {
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) {
                return "";
            }
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[16384];
            int read;
            while ((read = in.read(buffer)) > 0) {
                digest.update(buffer, 0, read);
            }
            byte[] hash = digest.digest();
            StringBuilder hex = new StringBuilder(hash.length * 2);
            for (byte b : hash) {
                hex.append(String.format(Locale.US, "%02x", b & 0xff));
            }
            return hex.toString();
        } catch (Throwable error) {
            return "";
        }
    }

    private void launchPendingInstall() {
        Uri uri = pendingInstallUri;
        if (uri == null) {
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                && !getPackageManager().canRequestPackageInstalls()) {
            updateStatus = "Permita instalar apps desconhecidos para concluir a atualização.";
            if (pendingInstallAsked) {
                return;
            }
            pendingInstallAsked = true;
            try {
                Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getPackageName()));
                startActivity(settings);
            } catch (Throwable error) {
                Toast.makeText(this, updateStatus, Toast.LENGTH_LONG).show();
            }
            return;
        }
        pendingInstallUri = null;
        pendingInstallAsked = false;
        try {
            Intent install = new Intent(Intent.ACTION_VIEW);
            install.setDataAndType(uri, "application/vnd.android.package-archive");
            install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(install);
            updateStatus = "Instalador aberto. Siga as instruções do Android.";
        } catch (Throwable error) {
            updateStatus = "Não foi possível abrir o instalador: " + error;
            Toast.makeText(this, updateStatus, Toast.LENGTH_LONG).show();
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && pageShown) {
            webView.evaluateJavascript(
                    "(function(){try{if(window.ZenCode&&typeof window.ZenCode.isOpen==='function'"
                    + "&&window.ZenCode.isOpen()){window.ZenCode.close();return '1';}}catch(e){}"
                    + "return '0';})()",
                    new ValueCallback<String>() {
                        @Override
                        public void onReceiveValue(String value) {
                            if ("\"1\"".equals(value) || "1".equals(value)) {
                                return;
                            }
                            if (webView != null && webView.canGoBack()) {
                                webView.goBack();
                            } else {
                                moveTaskToBack(true);
                            }
                        }
                    });
            return;
        }
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            moveTaskToBack(true);
        }
    }
}
