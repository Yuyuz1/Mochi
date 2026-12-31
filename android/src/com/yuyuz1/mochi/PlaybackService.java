package com.yuyuz1.mochi;

import android.app.*;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.*;

/** Android 10+ requires a foreground service for the lifetime of the projection.
 * We never create a virtual display. No image data is captured. */
public final class PlaybackService extends Service {
    static final String GRANT = "grant", RECEIVER = "receiver";
    private static final String CHANNEL = "mochi.music", STOP = "com.yuyuz1.mochi.STOP";
    private ResultReceiver sink;
    private MediaProjection projection;
    private AudioInput reader;

    @Override public IBinder onBind(Intent intent) { return null; }

    @SuppressWarnings("deprecation")
    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || STOP.equals(intent.getAction())) {
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        if (sink != null) finishCapture();
        sink = intent.getParcelableExtra(RECEIVER);
        Intent grant = intent.getParcelableExtra(GRANT);
        try {
            getSystemService(NotificationManager.class).createNotificationChannel(
                    new NotificationChannel(CHANNEL, "音乐律动", NotificationManager.IMPORTANCE_LOW));
            PendingIntent stop = PendingIntent.getService(this, 0,
                    new Intent(this, PlaybackService.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder notification = new Notification.Builder(this, CHANNEL)
                    .setContentTitle("Mochi · 音乐律动")
                    .setContentText("正在分析手机播放的声音，仅向小屏发送频谱强度。")
                    .setSmallIcon(android.R.drawable.ic_media_play)
                    .addAction(new Notification.Action.Builder(null, "停止律动", stop).build())
                    .setOngoing(true);
            if (Build.VERSION.SDK_INT >= 31)
                notification.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
            startForeground(1, notification.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            if (sink == null || grant == null) throw new IllegalStateException();
            projection = getSystemService(MediaProjectionManager.class)
                    .getMediaProjection(Activity.RESULT_OK, grant);
            if (projection == null) throw new IllegalStateException();
            projection.registerCallback(new MediaProjection.Callback() {
                @Override public void onStop() { stopSelf(startId); }
            }, new Handler(Looper.getMainLooper()));
            reader = new AudioInput(projection, sink);
        } catch (RuntimeException e) {
            if (sink != null) sink.send(AudioInput.FAILED, null);
            stopSelf(startId);
        }
        return START_NOT_STICKY;
    }

    private void finishCapture() {
        if (reader != null) reader.close();
        reader = null;
        if (projection != null) projection.stop();
        projection = null;
        if (sink != null) sink.send(AudioInput.STOPPED, null);
        sink = null;
    }

    @Override public void onDestroy() {
        finishCapture();
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
