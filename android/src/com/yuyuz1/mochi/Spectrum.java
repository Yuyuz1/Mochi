package com.yuyuz1.mochi;

import java.util.Arrays;

/** Same 16 logarithmic bands as the Apple assistant. Only unsigned levels leave the reader. */
final class Spectrum {
    static final int BANDS = 16;
    private static final int N = 2048;
    private final int channels;
    private final double floor, scale;
    private final int[] order = new int[N], bands = new int[N / 2];
    private final double[] window = new double[N], cosine = new double[N / 2], sine = new double[N / 2];
    private final double[] real = new double[N], imaginary = new double[N];
    private final double[] energy = new double[BANDS], envelope = new double[BANDS];
    private final short[] buffer;
    private double reference = .035;
    private int used;

    Spectrum(int rate, int channels, boolean mic) {
        if (rate < 8000 || channels < 1 || channels > 2) throw new IllegalArgumentException("format");
        this.channels = channels;
        buffer = new short[N * channels];
        floor = mic ? .0013 : .00015;
        scale = 4.0 / (32768.0 * N * Math.sqrt(channels));
        double spacing = Math.log(Math.min(13500, rate * .405) / 50) / (BANDS - 1);
        for (int i = 0; i < N; i++) {
            order[i] = Integer.reverse(i) >>> (32 - Integer.numberOfTrailingZeros(N));
            double phase = 2 * Math.PI * i / N;
            window[i] = .5 - .5 * Math.cos(phase);
            if (i >= N / 2) continue;
            cosine[i] = Math.cos(phase);
            sine[i] = -Math.sin(phase);
            double hz = (double) rate * i / N;
            bands[i] = hz < 35 || hz >= 16500 ? -1
                    : Math.min(BANDS - 1, Math.max(0, (int) Math.round(Math.log(hz / 50) / spacing)));
        }
    }

    void consume(short[] pcm, int count) {
        if (count < 0 || count > pcm.length || count % channels != 0)
            throw new IllegalArgumentException("incomplete PCM frame");
        for (int pos = 0; pos < count;) {
            int n = Math.min(count - pos, buffer.length - used);
            System.arraycopy(pcm, pos, buffer, used, n);
            pos += n;
            used += n;
            if (used == buffer.length) {
                measure();
                // Half overlap keeps sharp attacks out of the Hann window's quiet edges.
                used /= 2;
                System.arraycopy(buffer, used, buffer, 0, used);
            }
        }
    }

    private void transform(int channel) {
        Arrays.fill(imaginary, 0);
        for (int i = 0; i < N; i++) real[order[i]] = window[i] * buffer[i * channels + channel];
        for (int span = 2; span <= N; span *= 2) {
            int half = span / 2;
            for (int start = 0; start < N; start += span) {
                for (int j = 0; j < half; j++) {
                    int a = start + j, b = a + half, k = j * (N / span);
                    double x = cosine[k] * real[b] - sine[k] * imaginary[b];
                    double y = sine[k] * real[b] + cosine[k] * imaginary[b];
                    real[b] = real[a] - x;
                    imaginary[b] = imaginary[a] - y;
                    real[a] += x;
                    imaginary[a] += y;
                }
            }
        }
        for (int i = 0; i < bands.length; i++)
            if (bands[i] >= 0) energy[bands[i]] += real[i] * real[i] + imaginary[i] * imaginary[i];
    }

    private void measure() {
        Arrays.fill(energy, 0);
        // Mix power so opposite-phase stereo cannot cancel.
        for (int channel = 0; channel < channels; channel++) transform(channel);
        double peak = 0;
        for (int i = 0; i < BANDS; i++) {
            double position = (double) i / (BANDS - 1);
            energy[i] = Math.max(0, Math.sqrt(energy[i]) * scale - floor) * (1 + 1.5 * position * position);
            peak = Math.max(peak, energy[i]);
        }
        reference = Math.max(.006, Math.max(reference * .98, peak));
        for (int i = 0; i < BANDS; i++) {
            double level = Math.pow(Math.max(0, energy[i] / reference - .003), .55);
            envelope[i] = peak == 0 ? 0 : Math.max(level, envelope[i] * .75);
        }
    }

    byte[] levels() {
        byte[] result = new byte[BANDS];
        for (int i = 0; i < BANDS; i++) result[i] = (byte) Math.round(255 * envelope[i]);
        return result;
    }
}
