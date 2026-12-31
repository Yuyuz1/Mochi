package com.yuyuz1.mochi;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.os.Bundle;
import android.os.ResultReceiver;
import android.os.SystemClock;

/** The reader owns the recorder. A nonblocking read keeps shutdown independent of the audio driver. */
final class AudioInput implements AutoCloseable {
    static final int LEVELS = 1, FAILED = 2, STOPPED = 3;
    static final String BANDS = "bands";
    private final Thread reader;

    AudioInput(MediaProjection projection, ResultReceiver sink) {
        reader = new Thread(() -> capture(projection, sink), "Mochi audio");
        reader.start();
    }

    @Override public void close() { reader.interrupt(); }

    // This API is available from Android 10 only. Android 9 uses the microphone path.
    private static void playback(AudioRecord.Builder builder, MediaProjection projection) {
        builder.setAudioPlaybackCaptureConfig(new AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                .build());
    }

    private static void capture(MediaProjection projection, ResultReceiver sink) {
        AudioRecord input = null;
        try {
            boolean mic = projection == null;
            int mask = mic ? AudioFormat.CHANNEL_IN_MONO : AudioFormat.CHANNEL_IN_STEREO;
            int rate = 44100, channels = mic ? 1 : 2;
            int min = AudioRecord.getMinBufferSize(rate, mask, AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) throw new IllegalStateException();
            AudioRecord.Builder builder = new AudioRecord.Builder()
                    .setAudioFormat(new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(rate).setChannelMask(mask).build())
                    .setBufferSizeInBytes(Math.max(min * 2, (rate / 5) * channels * 2));
            if (mic) builder.setAudioSource(MediaRecorder.AudioSource.MIC);
            else playback(builder, projection);
            if (Thread.currentThread().isInterrupted()) return;
            input = builder.build();
            if (Thread.currentThread().isInterrupted()) return;
            input.startRecording();
            if (input.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING)
                throw new IllegalStateException();
            Spectrum meter = new Spectrum(rate, channels, mic);
            short[] buffer = new short[(rate / 20) * channels];
            long next = 0, last = SystemClock.elapsedRealtime();
            while (!Thread.currentThread().isInterrupted()) {
                int read = input.read(buffer, 0, buffer.length, AudioRecord.READ_NON_BLOCKING);
                long now = SystemClock.elapsedRealtime();
                if (read < 0 || now - last > 2000) throw new IllegalStateException();
                if (read == 0) {
                    Thread.sleep(8);
                    continue;
                }
                last = now;
                meter.consume(buffer, read);
                if (now >= next) {
                    Bundle frame = new Bundle();
                    frame.putByteArray(BANDS, meter.levels());
                    sink.send(LEVELS, frame);
                    next = now + 45;
                }
            }
        } catch (InterruptedException stopped) {
            Thread.currentThread().interrupt();
        } catch (RuntimeException unavailable) {
            if (!Thread.currentThread().isInterrupted()) sink.send(FAILED, null);
        } finally {
            if (input != null) input.release();
        }
    }
}
