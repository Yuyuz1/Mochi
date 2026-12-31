package com.yuyuz1.mochi;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Base64;
import java.util.Locale;
import java.util.TimeZone;
import java.util.zip.CRC32;

/** Firmware protocol 4 over a selected Wi-Fi network or a paired Bluetooth LE session. */
final class Panel {
    static final String[] MODES = {"clock", "face", "photo", "focus", "music"};
    static final String[] PHASES = {"work", "short", "long"};
    static final int[] MAX_MINUTES = {90, 30, 60};
    private static final String ORIGIN = "http://192.168.4.1/api/";

    interface Connection {
        HttpURLConnection open(URL url) throws IOException;
    }

    interface Radio {
        String exchange(String command, String expected) throws IOException;
    }

    interface Progress {
        boolean advance(int completed, int total);
    }

    static final class Rejected extends IOException {
        Rejected(String message) { super(message); }
    }

    static final class State {
        final int mode, home, brightness, face, phase, left, rounds, temperature, weatherCode;
        final boolean time, weather, online, playing, audio, photo, storage, pair, apKey;
        final String status, photoId, live;
        final int[] times = new int[3];

        State(JSONObject json) throws JSONException {
            if (json.getInt("version") != 4) throw new JSONException("protocol");
            mode = index(MODES, json.getString("mode"));
            home = index(MODES, json.getString("home"));
            if (home > 2) throw new JSONException("home");
            brightness = between(json.getInt("brightness"), 0, 100);
            face = between(json.getInt("face"), 0, 5);
            time = json.getBoolean("time");
            pair = json.getBoolean("pair");
            apKey = Boolean.TRUE.equals(json.opt("apKey"));
            weather = json.getBoolean("weather");
            temperature = json.getInt("temp10");
            weatherCode = json.getInt("code");
            online = json.getBoolean("online");
            playing = json.getBoolean("playing");
            audio = json.getBoolean("audio");
            // A missing field denotes legacy firmware. Never assume it can accept audio.
            live = json.has("live") ? json.getString("live") : null;
            if (live != null && (!(json.opt("live") instanceof String)
                    || (!live.isEmpty() && !live.matches("[0-9a-f]{8}"))))
                throw new JSONException("live");
            photo = json.getBoolean("photo");
            storage = json.getBoolean("storage");
            photoId = json.getString("photoId");
            if (photo ? !photoId.matches("[0-9a-f]{8}") : !photoId.isEmpty())
                throw new JSONException("photo");
            JSONObject focus = json.getJSONObject("focus");
            phase = index(PHASES, focus.getString("phase"));
            status = focus.getString("status");
            index(new String[]{"idle", "running", "paused", "done"}, status);
            rounds = between(focus.getInt("rounds"), 0, 65535);
            JSONArray values = focus.getJSONArray("times");
            if (values.length() != times.length) throw new JSONException("times");
            for (int i = 0; i < 3; i++) times[i] = between(values.getInt(i), 1, MAX_MINUTES[i]);
            left = between(focus.getInt("left"), 0, times[phase] * 60);
        }

        boolean running() { return "running".equals(status); }
        boolean paused() { return "paused".equals(status); }

        private static int between(int value, int min, int max) throws JSONException {
            if (value < min || value > max) throw new JSONException("range");
            return value;
        }

        private static int index(String[] choices, String value) throws JSONException {
            int idx = Arrays.asList(choices).indexOf(value);
            if (idx < 0) throw new JSONException("choice");
            return idx;
        }
    }

    private final Connection link;
    private final Radio radio;
    private boolean canSetPassword, canStream;
    Panel(Connection link) { this.link = link; this.radio = null; }
    Panel(Radio radio) { this.link = null; this.radio = radio; }

    private JSONObject request(String endpoint, String body) throws IOException, JSONException {
        HttpURLConnection c = link.open(new URL(ORIGIN + endpoint));
        try {
            boolean audio = endpoint.equals("live");
            c.setConnectTimeout(audio ? 800 : 1500);
            int timeout = body == null ? 2200 : 4500;
            if (audio) timeout = body.endsWith(" START") ? 1800 : 900;
            c.setReadTimeout(timeout);
            c.setUseCaches(false);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Connection", "close");
            if (body != null) {
                byte[] data = body.getBytes(StandardCharsets.US_ASCII);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(data.length);
                c.setRequestProperty("Content-Type", "text/plain");
                try (OutputStream out = c.getOutputStream()) { out.write(data); }
            }
            int code = c.getResponseCode();
            if (code == 400) throw new Rejected("小屏未接受操作，请检查当前状态后重试。");
            if (code != 200) throw new IOException("HTTP " + code);
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] chunk = new byte[1024];
                int length;
                while ((length = in.read(chunk)) != -1) {
                    if (out.size() + length > 4096) throw new IOException("response too large");
                    out.write(chunk, 0, length);
                }
                return new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            c.disconnect();
        }
    }

    State state() throws IOException, JSONException {
        State state;
        if (radio == null) state = new State(request("state", null));
        else {
            String reply = radio.exchange("INFO", "STATE ");
            if (reply == null || !reply.startsWith("STATE ")) throw new IOException("Invalid state reply");
            state = new State(new JSONObject(reply.substring(6)));
        }
        canSetPassword = state.apKey;
        canStream = state.live != null;
        return state;
    }

    void startLive(String id) throws IOException, JSONException { live(id, "START"); }
    void stopLive(String id) throws IOException, JSONException { live(id, "STOP"); }

    void levels(String id, byte[] values) throws IOException, JSONException {
        if (values.length != 16) throw new IllegalArgumentException("levels");
        StringBuilder hex = new StringBuilder(32);
        for (byte level : values)
            hex.append(Character.forDigit((level & 255) >> 4, 16)).append(Character.forDigit(level & 15, 16));
        live(id, hex.toString());
    }

    private void live(String id, String data) throws IOException, JSONException {
        if (!canStream) throw new Rejected("手机律动需要 v1.1.2 或更新的固件。");
        if (!id.matches("[0-9a-f]{8}")) throw new IllegalArgumentException("live id");
        String command = "LIVE " + id + " " + data;
        if (radio == null) {
            if (!request("live", command).getBoolean("ok")) throw new Rejected("小屏未接受律动。");
        } else if (data.equals("START")) {
            String reply = radio.exchange(command, "LIVE ");
            if ("LIVE ERROR".equals(reply)) throw new Rejected("小屏正忙，请先停止其他设备上的律动。");
            if (!"LIVE OK".equals(reply)) throw new IOException("Missing live acknowledgement");
        } else radio.exchange(command, null);
    }

    static boolean validPassword(CharSequence value) {
        if (value.length() < 8 || value.length() > 63) return false;
        for (int i = 0; i < value.length(); i++)
            if (value.charAt(i) < '!' || value.charAt(i) > '~') return false;
        return true;
    }

    void showHotspot() throws IOException {
        if (radio == null) throw new Rejected("请通过蓝牙连接小屏。");
        radio.exchange("PAIR", null);
    }

    // Only a paired BLE session may change credentials. Never fall back to HTTP or retry.
    boolean setHotspotPassword(String value) throws IOException {
        if (radio == null) throw new Rejected("请通过蓝牙连接小屏后修改热点密码。");
        if (!canSetPassword) throw new Rejected("修改密码需要 v1.1.1 或更新的固件。");
        if (!validPassword(value)) throw new IllegalArgumentException("Invalid hotspot password");
        StringBuilder command = new StringBuilder("APKEY ");
        for (int i = 0; i < value.length(); i++) {
            int c = value.charAt(i);
            command.append(Character.forDigit(c >> 4, 16)).append(Character.forDigit(c & 15, 16));
        }
        String reply = radio.exchange(command.toString(), "APKEY ");
        if ("APKEY OK".equals(reply)) return true;
        if ("APKEY SAME".equals(reply)) return false;
        if ("APKEY ERROR".equals(reply)) throw new Rejected("小屏未能保存密码，请检查热点状态后重试。");
        throw new IOException("No hotspot password acknowledgement");
    }

    private void write(String endpoint, String command) throws IOException, JSONException {
        if (radio != null) radio.exchange(command, null);
        else if (!request(endpoint, null).getBoolean("ok")) throw new Rejected("小屏未接受操作。");
    }

    private void photo(String command, String expected) throws IOException, JSONException {
        if (radio != null) {
            if (!expected.equals(radio.exchange(command, "PHOTO ")))
                throw new Rejected("小屏没有确认图片，请重试。");
        } else if (!request("photo", command).getBoolean("ok")) throw new Rejected("图片操作未完成。");
    }

    void syncTime() throws IOException, JSONException {
        long now = System.currentTimeMillis();
        int offset = TimeZone.getDefault().getOffset(now) / 60000;
        write("time?epoch=" + now / 1000 + "&offset=" + offset, "CLOCK " + now / 1000 + " " + offset);
    }

    void mode(int n) throws IOException, JSONException {
        if (n < 0 || n >= MODES.length) throw new IllegalArgumentException("mode");
        write("set?mode=" + MODES[n], "MODE " + MODES[n]);
    }

    void home(int n) throws IOException, JSONException {
        if (n < 0 || n > 2) throw new IllegalArgumentException("home");
        write("set?home=" + MODES[n], "HOME " + MODES[n]);
    }

    void face(int n) throws IOException, JSONException {
        if (n < 0 || n > 5) throw new IllegalArgumentException("face");
        write("set?face=" + n, "FACE " + n);
    }

    void brightness(int percent) throws IOException, JSONException {
        if (percent < 0 || percent > 100) throw new IllegalArgumentException("brightness");
        write("set?brightness=" + percent, "BRIGHT " + percent);
    }

    void timer(String action) throws IOException, JSONException {
        if (!Arrays.asList("start", "pause", "skip", "reset").contains(action))
            throw new IllegalArgumentException("action");
        write("focus?action=" + action, "FOCUS " + action.toUpperCase(Locale.ROOT));
    }

    void configure(int[] minutes) throws IOException, JSONException {
        if (minutes.length != 3) throw new IllegalArgumentException("times");
        StringBuilder endpoint = new StringBuilder("focus?action=set");
        for (int i = 0; i < 3; i++) {
            if (minutes[i] < 1 || minutes[i] > MAX_MINUTES[i]) throw new IllegalArgumentException("time");
            endpoint.append('&').append(PHASES[i]).append('=').append(minutes[i]);
        }
        write(endpoint.toString(), "FOCUS SET " + minutes[0] + " " + minutes[1] + " " + minutes[2]);
    }

    static byte[] rgb565(int[] pixels) {
        if (pixels.length != 240 * 240) throw new IllegalArgumentException("pixels");
        byte[] bytes = new byte[pixels.length * 2];
        int i = 0;
        for (int color : pixels) {
            int packed = ((color >> 8) & 0xf800) | ((color >> 5) & 0x07e0) | ((color >> 3) & 31);
            bytes[i++] = (byte) packed;
            bytes[i++] = (byte) (packed >> 8);
        }
        return bytes;
    }

    static String checksum(byte[] pixels) {
        CRC32 crc = new CRC32();
        crc.update(pixels);
        return String.format(Locale.ROOT, "%08x", crc.getValue());
    }

    void clearPhoto() throws IOException, JSONException { photo("PHOTO CLEAR", "PHOTO CLEARED"); }

    boolean upload(byte[] image, Progress progress) throws IOException, JSONException {
        if (image.length != 240 * 240 * 2) throw new IllegalArgumentException("image");
        String id = checksum(image);
        boolean started = false;
        try {
            photo("PHOTO BEGIN " + id, "PHOTO OK 0");
            started = true;
            int size = radio == null ? 2880 : 600;
            for (int p = 0; p < image.length; p += size) {
                if (!progress.advance(p, image.length)) return false;
                byte[] chunk = Arrays.copyOfRange(image, p, p + size);
                photo("PHOTO DATA " + p + " " + Base64.getEncoder().encodeToString(chunk),
                      "PHOTO OK " + (p + size));
            }
            if (!progress.advance(image.length, image.length)) return false;
            photo("PHOTO END", "PHOTO SAVED " + id);
            started = false;
            if (!id.equals(state().photoId)) throw new Rejected("未能确认图片，请检查小屏。");
            return true;
        } finally {
            if (started) {
                try { photo("PHOTO CANCEL", "PHOTO CANCELED"); }
                catch (IOException | JSONException ignored) { /* Firmware expires incomplete uploads. */ }
            }
        }
    }
}
