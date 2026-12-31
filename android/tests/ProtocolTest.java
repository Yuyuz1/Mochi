package com.yuyuz1.mochi;

import org.json.JSONException;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;

public final class ProtocolTest {
    interface Operation { void run() throws Exception; }

    static void rejects(Class<? extends Exception> expected, Operation op) throws Exception {
        try { op.run(); }
        catch (Exception e) {
            if (!expected.isInstance(e)) throw e;
            return;
        }
        throw new AssertionError("Expected " + expected);
    }

    static String roundTrip(String command, int mtu) throws IOException {
        Frames decoder = new Frames();
        byte[][] frames = Frames.encode(command, mtu);
        String message = null;
        for (int i = 0; i < frames.length; i++) {
            byte[] frame = frames[i];
            assert frame.length <= Math.min(244, mtu - 3);
            assert (frame[0] & 127) == i;
            assert (frame[0] < 0) == (i == frames.length - 1);
            assert message == null;
            message = decoder.accept(frame);
        }
        assert command.equals(message);
        return message;
    }

    static void frames() throws Exception {
        int count = 0;
        for (int mtu : new int[]{23, 27, 64, 185, 247, 517}) {
            for (int length = 1; length <= 832; length++) {
                char[] letters = new char[length];
                Arrays.fill(letters, 'X');
                roundTrip(new String(letters), mtu);
                count++;
            }
        }
        assert Arrays.equals(Frames.encode("INFO", 247)[0], new byte[]{(byte) 128, 73, 78, 70, 79});
        rejects(IOException.class, () -> Frames.encode("", 247));
        rejects(IOException.class, () -> Frames.encode("INFO\n", 247));
        rejects(IOException.class, () -> Frames.encode("中文", 247));
        rejects(IOException.class, () -> Frames.encode(new String(new char[833]), 247));
        rejects(IOException.class, () -> Frames.encode("INFO", 22));
        rejects(IOException.class, () -> new Frames().accept(new byte[]{(byte) 129, 65}));
        rejects(IOException.class, () -> new Frames().accept(new byte[]{(byte) 128}));
        rejects(IOException.class, () -> new Frames().accept(new byte[]{(byte) 128, 10}));
        rejects(IOException.class, () -> new Frames().accept(new byte[245]));
        Frames decoder = new Frames();
        assert decoder.accept(new byte[]{0, 65}) == null;
        assert "B".equals(decoder.accept(new byte[]{(byte) 128, 66}));
        System.out.println("PASS BLE framing: " + count + " round trips and malformed input checks");
    }

    static byte[] image() {
        int[] colors = new int[240 * 240];
        for (int i = 0; i < colors.length; i++) colors[i] = 0xff000000 | (i * 1234567 & 0xffffff);
        colors[0] = 0xffff0000;
        colors[1] = 0xff00ff00;
        colors[2] = 0xff0000ff;
        colors[3] = 0xffffffff;
        colors[4] = 0xff000000;
        byte[] bytes = Panel.rgb565(colors);
        assert bytes.length == 115200;
        assert Arrays.equals(Arrays.copyOf(bytes, 10), new byte[]{0, -8, -32, 7, 31, 0, -1, -1, 0, 0});
        assert "cbf43926".equals(Panel.checksum("123456789".getBytes(StandardCharsets.US_ASCII)));
        return bytes;
    }

    static final class MockRadio implements Panel.Radio {
        final List<String> commands = new ArrayList<>();
        final ByteArrayOutputStream pixels = new ByteArrayOutputStream();
        final JSONObject state;
        String id = "", saved = "";
        boolean corrupt;
        MockRadio(JSONObject state) { this.state = state; }

        public String exchange(String command, String expected) throws IOException {
            command = roundTrip(command, 247);
            commands.add(command);
            if (expected == null) return null;
            String answer;
            if ("INFO".equals(command)) {
                assert "STATE ".equals(expected);
                state.put("photo", !saved.isEmpty()).put("photoId", saved);
                answer = "STATE " + state;
            } else {
                assert "PHOTO ".equals(expected);
                if (command.startsWith("PHOTO BEGIN ")) {
                    id = command.substring(12);
                    assert id.matches("[0-9a-f]{8}");
                    pixels.reset();
                    answer = "PHOTO OK 0";
                } else if (command.startsWith("PHOTO DATA ")) {
                    String[] parts = command.split(" ");
                    assert Integer.parseInt(parts[2]) == pixels.size();
                    byte[] data = Base64.getDecoder().decode(parts[3]);
                    assert data.length == 600;
                    pixels.write(data);
                    answer = "PHOTO OK " + (pixels.size() + (corrupt ? 1 : 0));
                } else if ("PHOTO END".equals(command)) {
                    assert pixels.size() == 115200;
                    assert id.equals(Panel.checksum(pixels.toByteArray()));
                    saved = id;
                    answer = "PHOTO SAVED " + id;
                } else if ("PHOTO CANCEL".equals(command)) {
                    pixels.reset();
                    answer = "PHOTO CANCELED";
                } else if ("PHOTO CLEAR".equals(command)) {
                    saved = "";
                    answer = "PHOTO CLEARED";
                } else throw new AssertionError(command);
            }
            return roundTrip(answer, 23);
        }
    }

    static void ble(JSONObject initial, byte[] image) throws Exception {
        MockRadio peer = new MockRadio(initial);
        Panel link = new Panel(peer);
        for (int i = 0; i < 5; i++) link.mode(i);
        for (int i = 0; i < 3; i++) link.home(i);
        for (int i = 0; i < 6; i++) link.face(i);
        link.brightness(10);
        link.configure(new int[]{25, 5, 15});
        for (String action : new String[]{"start", "pause", "skip", "reset"}) link.timer(action);
        assert peer.commands.equals(Arrays.asList(
                "MODE clock", "MODE face", "MODE photo", "MODE focus", "MODE music",
                "HOME clock", "HOME face", "HOME photo",
                "FACE 0", "FACE 1", "FACE 2", "FACE 3", "FACE 4", "FACE 5",
                "BRIGHT 10", "FOCUS SET 25 5 15", "FOCUS START", "FOCUS PAUSE", "FOCUS SKIP", "FOCUS RESET"));
        link.syncTime();
        assert peer.commands.get(peer.commands.size() - 1).matches("CLOCK [0-9]{10} -?[0-9]{1,3}");
        assert link.upload(image, (n, total) -> n % 600 == 0);
        assert Arrays.equals(image, peer.pixels.toByteArray());
        assert peer.commands.stream().filter(s -> s.startsWith("PHOTO DATA ")).count() == 192;
        assert link.state().photoId.equals(Panel.checksum(image));
        assert !link.upload(image, (n, total) -> n < 600);
        assert peer.pixels.size() == 0;
        peer.corrupt = true;
        rejects(Panel.Rejected.class, () -> link.upload(image, (n, total) -> true));
        assert peer.pixels.size() == 0 && link.state().photo;
        link.clearPhoto();
        assert !link.state().photo;
        System.out.println("PASS simulated BLE commands, 192 photo blocks, cancellation and failed acknowledgements");
    }

    static void hotspot(JSONObject initial) throws Exception {
        JSONObject state = new JSONObject(initial.toString());
        state.remove("apKey");
        String sample = "Az09!~#&";
        Panel http = new Panel((Panel.Connection) url -> {
            throw new AssertionError("Hotspot credentials must never use HTTP");
        });
        rejects(Panel.Rejected.class, () -> http.setHotspotPassword(sample));
        rejects(Panel.Rejected.class, http::showHotspot);
        int[] writes = {0};
        String[] answer = {"APKEY OK"};
        Panel link = new Panel((command, expected) -> {
            if ("INFO".equals(command)) return "STATE " + state;
            if ("PAIR".equals(command)) {
                assert expected == null;
                state.put("pair", true);
                return null;
            }
            assert "APKEY ".equals(expected);
            assert command.startsWith("APKEY ");
            roundTrip(command, 23);
            writes[0]++;
            if (writes[0] == 2) {
                assert command.length() == 6 + 126;
                assert command.substring(6).matches("(7e){63}");
            } else assert command.equals("APKEY 417a3039217e2326");
            if (answer[0] == null) throw new IOException("timeout");
            return answer[0];
        });
        rejects(Panel.Rejected.class, () -> link.setHotspotPassword(sample));
        assert !link.state().apKey;
        link.showHotspot();
        assert link.state().pair;
        rejects(Panel.Rejected.class, () -> link.setHotspotPassword(sample));
        state.put("apKey", "true");
        assert !link.state().apKey;
        state.put("apKey", true);
        assert link.state().apKey;
        String max = new String(new char[63]).replace('\0', '~');
        for (String bad : new String[]{"", "1234567", max + "x", " " + sample, sample + " ",
                "1234 5678", sample + "\n", sample + "\u007f", sample + "中", sample + "！"})
            rejects(IllegalArgumentException.class, () -> link.setHotspotPassword(bad));
        assert writes[0] == 0;
        assert link.setHotspotPassword(sample);
        assert link.setHotspotPassword(max);
        answer[0] = "APKEY SAME";
        assert !link.setHotspotPassword(sample);
        answer[0] = "APKEY ERROR";
        rejects(Panel.Rejected.class, () -> link.setHotspotPassword(sample));
        answer[0] = "APKEY OK extra";
        rejects(IOException.class, () -> link.setHotspotPassword(sample));
        answer[0] = null;
        rejects(IOException.class, () -> link.setHotspotPassword(sample));
        state.put("apKey", false);
        assert !link.state().apKey;
        rejects(Panel.Rejected.class, () -> link.setHotspotPassword(sample));
        assert writes[0] == 6;
        System.out.println("PASS hotspot BLE-only guard, legacy firmware, password limits, PAIR, exact replies and no retries");
    }

    static void spectrum() throws Exception {
        for (int rate : new int[]{44100, 48000}) {
            for (int channels : new int[]{1, 2}) {
                for (int band = 0; band < 16; band++) {
                    Spectrum meter = new Spectrum(rate, channels, channels == 1);
                    double frequency = 50 * Math.pow(13500.0 / 50, band / 15.0);
                    short[] samples = new short[channels * (rate / 5)];
                    for (int i = 0; i < samples.length; i += channels) {
                        short value = (short) (6400 * Math.sin(2 * Math.PI * frequency * i / (rate * channels)));
                        samples[i] = value;
                        if (channels == 2) samples[i + 1] = (short) -value;
                    }
                    meter.consume(samples, samples.length);
                    byte[] levels = meter.levels();
                    Spectrum chunked = new Spectrum(rate, channels, channels == 1);
                    for (int p = 0; p < samples.length; p += 137 * channels) {
                        short[] chunk = Arrays.copyOfRange(samples, p, Math.min(samples.length, p + 137 * channels));
                        chunked.consume(chunk, chunk.length);
                    }
                    assert Arrays.equals(levels, chunked.levels());
                    assert (levels[band] & 255) > 200;
                    for (int i = 0; i < 16; i++)
                        assert i == band || (levels[band] & 255) > (levels[i] & 255);
                    Arrays.fill(samples, (short) 0);
                    for (int n = 0; n < 3; n++) meter.consume(samples, samples.length);
                    assert Arrays.equals(meter.levels(), new byte[16]);
                }
            }
        }
        Spectrum mic = new Spectrum(44100, 1, true);
        short[] noise = new short[4410];
        for (int i = 0; i < noise.length; i++) noise[i] = (short) (i * 13 % 17 - 8);
        mic.consume(noise, noise.length);
        assert Arrays.equals(mic.levels(), new byte[16]);
        rejects(IllegalArgumentException.class, () -> new Spectrum(44100, 2, false).consume(noise, 3));
        System.out.println("PASS 64 tones, all 16 bands, mono and opposite-phase stereo, noise gate and silence");
    }

    static void live(Panel wifi, JSONObject initial) throws Exception {
        String id = "feed37a2", other = "ae395fe1";
        byte[] beat = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, -128, -1};
        JSONObject state = new JSONObject(initial.toString());
        state.remove("live");
        List<String> writes = new ArrayList<>();
        String[] response = {"LIVE OK"};
        Panel link = new Panel((command, expected) -> {
            if ("INFO".equals(command)) return "STATE " + state;
            assert command.endsWith(" START") ? "LIVE ".equals(expected) : expected == null;
            writes.add(roundTrip(command, 23));
            return expected == null ? null : response[0];
        });
        assert link.state().live == null;
        rejects(Panel.Rejected.class, () -> link.startLive(id));
        assert writes.isEmpty();
        for (Object invalid : new Object[]{JSONObject.NULL, false, 10101010, "BADCAFFE", "aa", "aaaaaaaa1"}) {
            state.put("live", invalid);
            rejects(JSONException.class, link::state);
        }
        state.put("live", "");
        assert link.state().live.isEmpty();
        rejects(IllegalArgumentException.class, () -> link.startLive("START"));
        rejects(IllegalArgumentException.class, () -> link.levels(id, new byte[15]));
        link.startLive(id);
        link.levels(id, beat);
        link.stopLive(id);
        assert writes.equals(Arrays.asList("LIVE feed37a2 START",
                "LIVE feed37a2 000102030405060708090a0b0c0d80ff", "LIVE feed37a2 STOP"));
        response[0] = "LIVE ERROR";
        rejects(Panel.Rejected.class, () -> link.startLive(id));
        response[0] = "LIVE OK extra";
        rejects(IOException.class, () -> link.startLive(id));
        assert writes.size() == 5;
        assert wifi.state().live.isEmpty();
        rejects(Panel.Rejected.class, () -> wifi.levels(id, beat));
        wifi.startLive(id);
        assert id.equals(wifi.state().live) && wifi.state().mode == 4;
        rejects(Panel.Rejected.class, () -> wifi.startLive(other));
        rejects(Panel.Rejected.class, () -> wifi.stopLive(other));
        wifi.levels(id, new byte[16]);
        Panel.State silent = wifi.state();
        assert silent.audio && !silent.playing;
        wifi.levels(id, beat);
        assert wifi.state().playing;
        wifi.stopLive(id);
        assert wifi.state().live.isEmpty();
        wifi.startLive(other);
        wifi.mode(0);
        assert wifi.state().live.isEmpty();
        rejects(Panel.Rejected.class, () -> wifi.levels(other, beat));
        System.out.println("PASS BLE/Wi-Fi LIVE negotiation, exact payloads, ownership, legacy and manual stop");
    }

    static void wifi(Panel link, byte[] image) throws Exception {
        assert link.state().mode == 0;
        for (int i = 0; i < 5; i++) {
            link.mode(i);
            assert link.state().mode == i;
        }
        for (int i = 0; i < 3; i++) {
            link.home(i);
            assert link.state().home == i && link.state().mode == 4;
        }
        for (int i = 0; i < 6; i++) {
            link.face(i);
            assert link.state().mode == 1 && link.state().face == i;
        }
        link.syncTime();
        assert link.state().time;
        for (int value : new int[]{0, 73, 100}) {
            link.brightness(value);
            assert link.state().brightness == value;
        }
        link.configure(new int[]{90, 30, 60});
        assert link.state().left == 5400;
        link.timer("start");
        assert link.state().running();
        link.timer("pause");
        assert link.state().paused();
        rejects(Panel.Rejected.class, () -> link.configure(new int[]{25, 5, 15}));
        link.timer("start");
        link.timer("skip");
        assert link.state().phase == 1 && link.state().left == 1800;
        link.timer("reset");
        assert link.state().phase == 0 && link.state().rounds == 0;
        link.configure(new int[]{1, 1, 1});
        assert link.state().left == 60;
        rejects(IllegalArgumentException.class, () -> link.home(3));
        rejects(IllegalArgumentException.class, () -> link.home(4));
        rejects(IllegalArgumentException.class, () -> link.face(6));
        rejects(IllegalArgumentException.class, () -> link.brightness(101));
        rejects(IllegalArgumentException.class, () -> link.timer("bad"));
        rejects(IllegalArgumentException.class, () -> link.configure(new int[]{0, 1, 1}));
        rejects(IllegalArgumentException.class, () -> link.configure(new int[]{1, 31, 1}));
        rejects(IllegalArgumentException.class, () -> link.configure(new int[]{1, 2, 61}));
        rejects(IllegalArgumentException.class, () -> link.upload(new byte[1], (n, total) -> true));
        int[] blocks = {0};
        assert link.upload(image, (n, total) -> n == 2880 * blocks[0]++ && total == 115200);
        assert blocks[0] == 41;
        assert link.state().mode == 2 && link.state().photoId.equals(Panel.checksum(image));
        assert !link.upload(image, (n, total) -> n < 2880);
        assert link.state().photo;
        link.clearPhoto();
        assert !link.state().photo;
        System.out.println("PASS Wi-Fi loopback: 5 pages, 3 homes, 6 faces, clock, brightness, timer and 40 photo blocks");
    }

    public static void main(String[] args) throws Exception {
        if (!ProtocolTest.class.desiredAssertionStatus()) throw new AssertionError("Run with -ea");
        frames();
        spectrum();
        String address = "http://127.0.0.1:" + Integer.parseInt(args[0]);
        Panel wifi = new Panel((Panel.Connection) url -> {
            assert "192.168.4.1".equals(url.getHost()) && url.getPath().startsWith("/api/");
            return (HttpURLConnection) new URL(address + url.getFile()).openConnection(Proxy.NO_PROXY);
        });
        byte[] image = image();
        wifi(wifi, image);
        byte[] data;
        try (java.io.InputStream in = new URL(address + "/api/state").openConnection(Proxy.NO_PROXY).getInputStream()) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            int b;
            while ((b = in.read()) >= 0) buffer.write(b);
            data = buffer.toByteArray();
        }
        JSONObject state = new JSONObject(new String(data, StandardCharsets.UTF_8));
        live(wifi, state);
        ble(state, image);
        hotspot(state);
        rejects(JSONException.class, () -> new Panel.State(new JSONObject(state.toString()).put("home", "music")));
        rejects(JSONException.class, () -> new Panel.State(new JSONObject(state.toString()).put("version", 9)));
        rejects(JSONException.class, () -> new Panel.State(new JSONObject(state.toString()).put("face", 6)));
        rejects(JSONException.class, () -> new Panel.State(new JSONObject(state.toString()).put("photo", true)));
        rejects(JSONException.class, () -> new Panel.State(new JSONObject(state.toString()).put("brightness", -1)));
        System.out.println("PASS malformed state checks");
    }
}
