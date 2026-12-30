package com.yuyuz1.mochi;

import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** One message at a time. The BLE link supplies authentication and encryption. */
final class Frames {
    private static final int LIMIT = 832;
    private final byte[] buffer = new byte[LIMIT];
    private int length, next;

    static byte[][] encode(String command, int mtu) throws IOException {
        if (mtu < 23 || command.isEmpty() || command.length() > LIMIT)
            throw new IOException("Invalid BLE message size");
        for (int i = 0; i < command.length(); i++)
            if (command.charAt(i) < 32 || command.charAt(i) > 126)
                throw new IOException("Invalid BLE message");
        byte[] text = command.getBytes(StandardCharsets.US_ASCII);
        int size = Math.min(244, mtu - 3) - 1;
        byte[][] frames = new byte[(text.length + size - 1) / size][];
        for (int i = 0; i < frames.length; i++) {
            int n = Math.min(size, text.length - i * size);
            byte[] frame = new byte[n + 1];
            frame[0] = (byte) (i | (i == frames.length - 1 ? 128 : 0));
            System.arraycopy(text, i * size, frame, 1, n);
            frames[i] = frame;
        }
        return frames;
    }

    String accept(byte[] frame) throws IOException {
        if (frame == null || frame.length < 2 || frame.length > 244)
            throw new IOException("Invalid BLE fragment size");
        int index = frame[0] & 127;
        if (index == 0) next = length = 0;
        if (index != next || length + frame.length - 1 > LIMIT)
            throw new IOException("Incomplete BLE message");
        for (int i = 1; i < frame.length; i++) {
            if (frame[i] < 32 || frame[i] > 126) throw new IOException("Invalid BLE response");
            buffer[length++] = frame[i];
        }
        next++;
        if ((frame[0] & 128) == 0) return null;
        String message = new String(buffer, 0, length, StandardCharsets.US_ASCII);
        length = next = 0;
        return message;
    }
}
