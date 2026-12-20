package com.kore.mobile;

import android.content.Context;
import android.system.Os;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

public final class RuntimeManager {
    public static final int MOBILE_PORT = 42991;
    public static final int OPENCODE_PORT = 42989;
    public static final int DAEMON_PORT = 42990;
    public static final int GATEWAY_PORT = 4299;
    private static final String RUNTIME_VERSION = "50";
    private static final String DEFAULT_MODEL = "opencode/deepseek-v4.1-flash-free";
    private static final String TERMUX_PREFIX = "/data/data/com.termux/files/usr";

    public interface Progress {
        void update(String message);
    }

    private RuntimeManager() {
    }

    public static File filesDir(Context context) {
        return context.getFilesDir();
    }

    public static File usrDir(Context context) {
        return new File(filesDir(context), "usr");
    }

    public static File homeDir(Context context) {
        return new File(filesDir(context), "home");
    }

    public static File zencodeDir(Context context) {
        return new File(filesDir(context), "ZenCode");
    }

    public static File configDir(Context context) {
        return new File(homeDir(context), ".config/opencode1/opencode");
    }

    public static File dataDir(Context context) {
        return new File(homeDir(context), ".local/share/opencode1/opencode");
    }

    public static File zencodeDataDir(Context context) {
        return new File(homeDir(context), ".local/share/ZenCode");
    }

    public static File tmpDir(Context context) {
        return new File(filesDir(context), "tmp");
    }

    public static File logFile(Context context) {
        return new File(zencodeDataDir(context), "mobile/app.log");
    }

    public static File tokenFile(Context context) {
        return new File(zencodeDataDir(context), "mobile/access.token");
    }

    public static File androidOpenUrlFile(Context context) {
        return new File(zencodeDataDir(context), "run/android-open-url");
    }

    private static File markerFile(Context context) {
        return new File(usrDir(context), ".zencode-runtime-version");
    }

    public static void prepare(Context context, Progress progress) throws IOException {
        File files = filesDir(context);
        File usr = usrDir(context);
        File home = homeDir(context);
        File zencode = zencodeDir(context);
        File config = configDir(context);
        File agents = new File(config, "agents");
        ensureDir(files);
        ensureDir(home);
        ensureStorageLinks(home);
        migrateLegacyData(new File(home, ".local/share/Kore"), zencodeDataDir(context));
        ensureDir(tmpDir(context));
        ensureDir(config);
        ensureDir(agents);
        ensureDir(zencodeDataDir(context));
        ensureDir(new File(zencodeDataDir(context), "mobile"));

        String have = markerFile(context).isFile() ? readText(markerFile(context)).trim() : "";
        boolean needExtract = !RUNTIME_VERSION.equals(have)
                || !new File(usr, "bin/python3.14").isFile()
                || !new File(usr, "bin/bun").isFile()
                || !new File(usr, "lib/opencode/index.js").isFile();
        if (needExtract) {
            if (progress != null) {
                progress.update("Preparando arquivos (primeira vez)...");
            }
            deleteRecursive(usr);
            deleteRecursive(zencode);
            ensureDir(usr);
            ensureDir(zencode);
            extractRuntime(context, usr, home, config, agents, progress);
            if (progress != null) {
                progress.update("Ajustando runtime...");
            }
            rewritePrefix(new File(usr, "lib/opencode"), TERMUX_PREFIX, usr.getAbsolutePath());
            rewritePrefix(new File(zencode, "src"), TERMUX_PREFIX, usr.getAbsolutePath());
            markExecutable(new File(usr, "bin"));
            markExecutable(new File(usr, "libexec"));
            markExecutable(new File(usr, "share/git-core/templates"));
            markExecutable(new File(zencode, "assets"));
            writeText(markerFile(context), RUNTIME_VERSION);
        }
        File legacyRuntime = new File(files, "Kore");
        if (legacyRuntime.exists()) {
            deleteRecursive(legacyRuntime);
        }
        ensureDir(agents);
        for (String legacyName : new String[] {"animecode-infinity", "kore-infinity", "zencode-infinity"}) {
            File legacyInfinity = new File(new File(config, "skills"), legacyName);
            if (legacyInfinity.exists()) {
                deleteRecursive(legacyInfinity);
            }
        }
        ensureGatewayConfig(context);
    }

    private static void migrateLegacyData(File legacy, File target) throws IOException {
        if (legacy == null || !legacy.isDirectory()) {
            return;
        }
        if (!target.exists()) {
            ensureDir(target.getParentFile());
            if (legacy.renameTo(target)) {
                return;
            }
        }
        mergeLegacyDir(legacy, target);
    }

    private static void mergeLegacyDir(File source, File target) throws IOException {
        File[] items = source.listFiles();
        if (items == null) {
            return;
        }
        ensureDir(target);
        for (File item : items) {
            File out = new File(target, item.getName());
            if (item.isDirectory()) {
                if (!out.exists() || out.isDirectory()) {
                    mergeLegacyDir(item, out);
                }
            } else if (!out.exists() && !out.isDirectory()) {
                try (FileInputStream in = new FileInputStream(item);
                        FileOutputStream os = new FileOutputStream(out)) {
                    byte[] buffer = new byte[8192];
                    int read;
                    while ((read = in.read(buffer)) > 0) {
                        os.write(buffer, 0, read);
                    }
                }
            }
        }
    }

    private static void ensureGatewayConfig(Context context) {
        File cfgJson = new File(configDir(context), "opencode.json");
        File cfgJsonc = new File(configDir(context), "opencode.jsonc");
        if (!cfgJson.isFile() || cfgJsonc.exists()) {
            return;
        }
        try {
            org.json.JSONObject root = new org.json.JSONObject(readText(cfgJson));
            String baseUrl = "http://127.0.0.1:" + GATEWAY_PORT + "/v1";
            boolean changed = false;
            for (String key : new String[] {"provider", "providers"}) {
                org.json.JSONObject provider = root.optJSONObject(key);
                if (provider == null) {
                    continue;
                }
                if (stripGatewayOpencode(provider, baseUrl)) {
                    changed = true;
                }
                org.json.JSONObject opennexus = provider.optJSONObject("opennexus");
                if (opennexus != null) {
                    org.json.JSONObject options = opennexus.optJSONObject(
                            "providers".equals(key) ? "settings" : "options");
                    if (options != null && options.has("baseURL")) {
                        options.put("baseURL", baseUrl);
                        changed = true;
                    }
                }
            }
            String model = root.optString("model", "");
            if (!root.has("model") || model.startsWith("opennexus/")) {
                root.put("model", DEFAULT_MODEL);
                changed = true;
            }
            if (!root.has("default_agent")
                    && new File(configDir(context), "agents/ayron.md").isFile()) {
                root.put("default_agent", "ayron");
                changed = true;
            }
            if (changed) {
                writeText(cfgJson, root.toString(2) + "\n");
            }
        } catch (Exception ignored) {
        }
    }

    private static boolean stripGatewayOpencode(org.json.JSONObject provider, String baseUrl) {
        org.json.JSONObject opencode = provider.optJSONObject("opencode");
        if (opencode == null) {
            return false;
        }
        String url = providerBaseUrl(opencode);
        String alt = baseUrl.replace("127.0.0.1", "localhost");
        if (url == null || !(url.equals(baseUrl) || url.equals(alt))) {
            return false;
        }
        provider.remove("opencode");
        return true;
    }

    private static String providerBaseUrl(org.json.JSONObject entry) {
        org.json.JSONObject sub = entry.optJSONObject("options");
        if (sub == null) {
            sub = entry.optJSONObject("settings");
        }
        String url = sub == null ? "" : sub.optString("baseURL", "");
        url = url.trim();
        return url.isEmpty() ? null : url;
    }

    private static void extractRuntime(Context context, File usr, File home, File config,
            File agents, Progress progress) throws IOException {
        File files = filesDir(context);
        int count = 0;
        try (ZipInputStream zin = new ZipInputStream(context.getAssets().open("runtime.zip"))) {
            ZipEntry entry;
            while ((entry = zin.getNextEntry()) != null) {
                String name = entry.getName().replace('\\', '/');
                if (name.startsWith("/") || name.contains("..") || name.endsWith("/")) {
                    continue;
                }
                if (name.startsWith("defaults/agents/")) {
                    String leaf = name.substring("defaults/agents/".length());
                    if (!leaf.contains("/")) {
                        File dst = new File(agents, leaf);
                        writeStream(zin, dst);
                    }
                    continue;
                }
                if (name.equals("defaults/opencode.json")) {
                    File dstJson = new File(config, "opencode.json");
                    File dstJsonc = new File(config, "opencode.jsonc");
                    if (!dstJson.exists() && !dstJsonc.exists()) {
                        writeStream(zin, dstJson);
                    }
                    continue;
                }
                if (!name.startsWith("usr/") && !name.startsWith("ZenCode/")) {
                    continue;
                }
                File dst = new File(files, name);
                ensureDir(dst.getParentFile());
                writeStream(zin, dst);
                count++;
                if (progress != null && count % 40 == 0) {
                    progress.update("Extraindo runtime (" + count + " arquivos)...");
                }
            }
        }
    }

    private static void rewritePrefix(File root, String oldPrefix, String newPrefix) throws IOException {
        if (root == null || !root.exists()) {
            return;
        }
        if (root.isFile()) {
            rewriteFile(root, oldPrefix.getBytes(StandardCharsets.UTF_8),
                    newPrefix.getBytes(StandardCharsets.UTF_8));
            return;
        }
        File[] children = root.listFiles();
        if (children == null) {
            return;
        }
        for (File child : children) {
            rewritePrefix(child, oldPrefix, newPrefix);
        }
    }

    private static void rewriteFile(File file, byte[] oldBytes, byte[] newBytes) throws IOException {
        long length = file.length();
        if (length < oldBytes.length || length > 64L * 1024L * 1024L) {
            return;
        }
        byte[] probe = new byte[(int) Math.min(length, 8192L)];
        int probed = 0;
        try (FileInputStream in = new FileInputStream(file)) {
            while (probed < probe.length) {
                int read = in.read(probe, probed, probe.length - probed);
                if (read < 0) {
                    break;
                }
                probed += read;
            }
        }
        if (isBinary(probe, probed)) {
            return;
        }
        byte[] data = readAll(file);
        int pos = indexOf(data, oldBytes, 0);
        if (pos < 0) {
            return;
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream(data.length + 4096);
        int start = 0;
        while (pos >= 0) {
            out.write(data, start, pos - start);
            out.write(newBytes);
            start = pos + oldBytes.length;
            pos = indexOf(data, oldBytes, start);
        }
        out.write(data, start, data.length - start);
        File tmp = new File(file.getParentFile(), file.getName() + ".zencodetmp");
        try (FileOutputStream fos = new FileOutputStream(tmp)) {
            out.writeTo(fos);
        }
        if (!file.delete()) {
            tmp.delete();
            throw new IOException("Falha ao substituir " + file.getAbsolutePath());
        }
        if (!tmp.renameTo(file)) {
            try (FileOutputStream fos = new FileOutputStream(file)) {
                out.writeTo(fos);
            }
            tmp.delete();
        }
    }

    private static boolean isBinary(byte[] data, int length) {
        if (length >= 4 && data[0] == 0x7f && data[1] == 'E'
                && data[2] == 'L' && data[3] == 'F') {
            return true;
        }
        int limit = Math.min(length, 8192);
        for (int i = 0; i < limit; i++) {
            if (data[i] == 0) {
                return true;
            }
        }
        return false;
    }

    private static int indexOf(byte[] haystack, byte[] needle, int start) {
        if (needle.length == 0) {
            return start;
        }
        int limit = haystack.length - needle.length;
        byte first = needle[0];
        for (int i = start; i <= limit; i++) {
            if (haystack[i] != first) {
                continue;
            }
            int j = 1;
            while (j < needle.length && haystack[i + j] == needle[j]) {
                j++;
            }
            if (j == needle.length) {
                return i;
            }
        }
        return -1;
    }

    public static Map<String, String> buildEnv(Context context) {
        File usr = usrDir(context);
        File home = homeDir(context);
        File zencode = zencodeDir(context);
        File config = configDir(context);
        File data = dataDir(context);
        File tmp = tmpDir(context);
        Map<String, String> env = new HashMap<>();
        env.put("HOME", home.getAbsolutePath());
        env.put("PREFIX", usr.getAbsolutePath());
        env.put("TMPDIR", tmp.getAbsolutePath());
        env.put("EXTERNAL_STORAGE", "/storage/emulated/0");
        env.put("ZENCODE_STORAGE_DIR", "/storage/emulated/0");
        env.put("PATH", usr.getAbsolutePath() + "/bin:/system/bin:/system/xbin");
        env.put("LD_LIBRARY_PATH", usr.getAbsolutePath() + "/lib");
        env.put("PYTHONHOME", usr.getAbsolutePath());
        env.put("PYTHONPATH", new File(zencode, "src").getAbsolutePath());
        File cert = new File(usr, "etc/tls/cert.pem");
        env.put("SSL_CERT_FILE", cert.getAbsolutePath());
        env.put("CURL_CA_BUNDLE", cert.getAbsolutePath());
        env.put("GIT_SSL_CAINFO", cert.getAbsolutePath());
        env.put("SHELL", new File(usr, "bin/bash").getAbsolutePath());
        env.put("GIT_EXEC_PATH", new File(usr, "libexec/git-core").getAbsolutePath());
        env.put("GIT_TEMPLATE_DIR", new File(usr, "share/git-core/templates").getAbsolutePath());
        env.put("ZENCODE_DATA_HOME", new File(home, ".local/share").getAbsolutePath());
        env.put("ZENCODE_ANDROID_OPEN_URL_FILE", androidOpenUrlFile(context).getAbsolutePath());
        env.put("ZENCODE_OPENCODE_CONFIG_DIR", config.getAbsolutePath());
        env.put("ZENCODE_APP", "1");
        env.put("OPENNEXUS_NEWCHAT", "1");
        env.put("ZENCODE_OPENCODE_DATA_DIR", data.getAbsolutePath());
        env.put("XDG_CONFIG_HOME", new File(home, ".config/opencode1").getAbsolutePath());
        env.put("XDG_DATA_HOME", new File(home, ".local/share/opencode1").getAbsolutePath());
        env.put("XDG_CACHE_HOME", new File(home, ".cache/opencode1").getAbsolutePath());
        env.put("XDG_STATE_HOME", new File(home, ".local/state/opencode1").getAbsolutePath());
        env.put("ZENCODE_OPENCODE_CLI", new File(usr, "bin/opencode").getAbsolutePath());
        env.put("ZENCODE_MOBILE_PORT", String.valueOf(MOBILE_PORT));
        env.put("ZENCODE_MOBILE_OPENCODE_PORT", String.valueOf(OPENCODE_PORT));
        env.put("ZENCODE_DAEMON_PORT", String.valueOf(DAEMON_PORT));
        env.put("ZENCODE_GATEWAY_PORT", String.valueOf(GATEWAY_PORT));
        env.put("ZENCODE_GATEWAY_ALLOW_DIRECT", "1");
        env.put("ZENCODE_GATEWAY_INPLACE_RESET", "0");
        env.put("ZENCODE_AETHER_H2", "1");
        env.put("ZENCODE_PROXY_PORT", "42987");
        env.put("OUC_SERVICE_PROXY_PORT", "42987");
        env.put("ZENCODE_SANDBOX_PORT", "42987");
        env.put("ZENCODE_EMBED_RELAY_PORT", "42992");
        env.put("ZENCODE_EMBED_USQUE_PORT", "42993");
        env.put("ZENCODE_AETHER_RELAY_PORT", "42994");
        env.put("ZENCODE_AETHER_PROXY_PORT", "42995");
        env.put("ZENCODE_BRIDGE_PORT", "42996");
        env.put("OPENCODE_DISABLE_AUTOUPDATE", "1");
        return env;
    }

    public static List<String> buildArgv(Context context) {
        List<String> argv = new ArrayList<>();
        argv.add(new File(usrDir(context), "bin/python3.14").getAbsolutePath());
        argv.add(new File(zencodeDir(context), "src/zencode_mobile.py").getAbsolutePath());
        argv.add("run");
        return argv;
    }

    public static String readToken(Context context) {
        File file = tokenFile(context);
        if (!file.isFile()) {
            return null;
        }
        try {
            String token = readText(file).trim();
            return token.isEmpty() ? null : token;
        } catch (IOException exc) {
            return null;
        }
    }

    public static boolean isProxyUp() {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress("127.0.0.1", MOBILE_PORT), 800);
            return true;
        } catch (IOException exc) {
            return false;
        }
    }

    public static boolean isOpencodeReady() {
        HttpURLConnection conn = null;
        try {
            URL url = new URL("http://127.0.0.1:" + MOBILE_PORT + "/__zencode/health");
            conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(1000);
            conn.setReadTimeout(1600);
            conn.setRequestProperty("Accept", "application/json");
            int code = conn.getResponseCode();
            if (code != 200) {
                return false;
            }
            InputStream in = conn.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
                if (out.size() > 65536) {
                    break;
                }
            }
            in.close();
            org.json.JSONObject data = new org.json.JSONObject(out.toString("UTF-8"));
            if (!data.optBoolean("ok", false)) {
                return false;
            }
            if (!data.has("opencode_ready")) {
                return true;
            }
            return data.optBoolean("opencode_ready", false);
        } catch (Throwable ignored) {
            return false;
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private static void markExecutable(File target) {
        if (target == null || !target.exists()) {
            return;
        }
        if (target.isDirectory()) {
            File[] children = target.listFiles();
            if (children != null) {
                for (File child : children) {
                    markExecutable(child);
                }
            }
            return;
        }
        target.setExecutable(true, false);
    }

    public static void deleteRecursive(File target) {
        if (target == null || !target.exists()) {
            return;
        }
        if (target.isDirectory()) {
            File[] children = target.listFiles();
            if (children != null) {
                for (File child : children) {
                    deleteRecursive(child);
                }
            }
        }
        target.delete();
    }


    private static void ensureStorageLinks(File home) {
        File storage = new File(home, "storage");
        try {
            ensureDir(storage);
        } catch (IOException exc) {
            return;
        }
        String[][] links = {
                {"shared", "/storage/emulated/0"},
                {"downloads", "/storage/emulated/0/Download"},
                {"dcim", "/storage/emulated/0/DCIM"},
                {"pictures", "/storage/emulated/0/Pictures"},
                {"movies", "/storage/emulated/0/Movies"},
                {"music", "/storage/emulated/0/Music"},
                {"documents", "/storage/emulated/0/Documents"},
        };
        for (String[] item : links) {
            File link = new File(storage, item[0]);
            try {
                String current = Os.readlink(link.getAbsolutePath());
                if (item[1].equals(current)) {
                    continue;
                }
                link.delete();
            } catch (Exception exc) {
                if (link.exists()) {
                    continue;
                }
            }
            try {
                Os.symlink(item[1], link.getAbsolutePath());
            } catch (Exception ignored) {
            }
        }
    }

    private static void ensureDir(File dir) throws IOException {
        if (dir == null) {
            throw new IOException("Diretório inválido");
        }
        if (dir.isDirectory()) {
            return;
        }
        if (dir.exists() && !dir.delete()) {
            throw new IOException("Não foi possível preparar " + dir.getAbsolutePath());
        }
        if (!dir.mkdirs() && !dir.isDirectory()) {
            throw new IOException("Não foi possível criar " + dir.getAbsolutePath());
        }
    }

    private static byte[] readAll(File file) throws IOException {
        try (FileInputStream in = new FileInputStream(file);
             ByteArrayOutputStream out = new ByteArrayOutputStream((int) Math.min(file.length(), 16 * 1024 * 1024))) {
            byte[] buffer = new byte[16384];
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
            }
            return out.toByteArray();
        }
    }

    private static String readText(File file) throws IOException {
        return new String(readAll(file), StandardCharsets.UTF_8);
    }

    private static void writeText(File file, String text) throws IOException {
        ensureDir(file.getParentFile());
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static void writeStream(InputStream in, File file) throws IOException {
        ensureDir(file.getParentFile());
        try (FileOutputStream out = new FileOutputStream(file)) {
            byte[] buffer = new byte[32768];
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
            }
        }
    }
}
