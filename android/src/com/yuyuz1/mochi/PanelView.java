package com.yuyuz1.mochi;

import android.content.Context;
import android.graphics.*;
import android.os.SystemClock;
import android.view.View;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Lightweight previews only. The firmware owns the clock, timer, animations and saved photo. */
final class PanelView extends View {
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Bitmap moods;
    private final SimpleDateFormat day = new SimpleDateFormat("M 月 d 日  ·  EEEE", Locale.CHINA);
    private final SimpleDateFormat hour = new SimpleDateFormat("HH:mm", Locale.CHINA);
    private final Path clip = new Path();
    private final RectF bounds = new RectF();
    private Panel.State state;
    private int mode;
    private Bitmap picture;
    private byte[] local;
    private final float[] bars = new float[Spectrum.BANDS], peaks = new float[Spectrum.BANDS];
    private long lastFrame;

    PanelView(Context context) {
        super(context);
        moods = BitmapFactory.decodeResource(getResources(), R.drawable.moods);
    }

    void update(int page, Panel.State value, Bitmap image) {
        mode = page;
        state = value;
        picture = image;
        invalidate();
    }

    void levels(byte[] frame) {
        local = frame;
        if (frame == null) {
            java.util.Arrays.fill(bars, 0);
            java.util.Arrays.fill(peaks, 0);
        } else {
            long now = SystemClock.uptimeMillis();
            float dt = Math.min(1f, (now - lastFrame) / 1000f);
            lastFrame = now;
            for (int i = 0; i < frame.length; i++) {
                float target = (frame[i] & 255) * (126f / 255f);
                bars[i] = Math.max(target, bars[i] - 215 * dt);
                peaks[i] = Math.max(bars[i], peaks[i] - 115 * dt);
            }
        }
        invalidate();
    }

    private void label(Canvas c, String s, float y, float size, int color, boolean bold) {
        p.setStyle(Paint.Style.FILL);
        p.setTextAlign(Paint.Align.CENTER);
        p.setTextSize(size);
        p.setColor(color);
        p.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        c.drawText(s, 160, y, p);
    }

    private void fill(Canvas c, int color) {
        c.drawColor(color);
        p.setColor(0xffffffff);
    }

    @Override protected void onDraw(Canvas c) {
        int saved = c.save();
        float w = getWidth(), h = getHeight();
        bounds.set(0, 0, w, h);
        clip.reset();
        clip.addRoundRect(bounds, h * .095f, h * .095f, Path.Direction.CW);
        c.clipPath(clip);
        float scale = Math.min(w / 320f, h / 200f);
        c.translate((w - 320 * scale) / 2f, (h - 200 * scale) / 2f);
        c.scale(scale, scale);
        p.setStyle(Paint.Style.FILL);
        if (mode == 1) {
            int mood = state == null ? 1 : state.face;
            int x = 10 + mood % 3 * 250, y = 10 + mood / 3 * 250;
            fill(c, moods.getPixel(x, y));
            c.drawBitmap(moods, new Rect(x, y, x + 240, y + 240), new RectF(60, 0, 260, 200), p);
        } else if (mode == 2) {
            fill(c, 0xff101522);
            if (picture == null) {
                label(c, state != null && state.photo ? "小屏已保存图片" : "从手机选择图片", 98, 18, -1, true);
                label(c, "240 × 240   ·   JPG / PNG / WebP", 127, 12, 0xffb1bbcf, false);
            } else {
                c.drawBitmap(picture, null, new RectF(60, 0, 260, 200), p);
            }
        } else if (mode == 3) {
            timer(c);
        } else if (mode == 4) {
            spectrum(c);
        } else {
            clock(c);
        }
        c.restoreToCount(saved);
    }

    private void timer(Canvas c) {
        fill(c, 0xff101522);
        int phase = state == null ? 0 : state.phase;
        int remaining = state == null ? 1500 : state.left;
        float fraction = state == null ? 1f : remaining / (60f * state.times[phase]);
        int accent = phase == 0 ? 0xffff7269 : 0xff56deba;
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(7);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setColor(0xff31394a);
        c.drawCircle(160, 100, 85, p);
        p.setColor(accent);
        c.drawArc(75, 15, 245, 185, -90, fraction * 360, false, p);
        String title = phase == 0 ? "专注" : phase == 1 ? "短休息" : "长休息";
        if (state != null && state.paused()) title += "已暂停";
        if (state != null && "done".equals(state.status)) title = "下一段 · " + title;
        label(c, title, 66, 14, accent, true);
        label(c, String.format(Locale.ROOT, "%02d:%02d", remaining / 60, remaining % 60), 114, 39, -1, true);
        label(c, "已完成 " + (state == null ? 0 : state.rounds) + " 轮", 143, 13, 0xffbdc7d8, false);
    }

    private void spectrum(Canvas c) {
        fill(c, 0xff0a0d1b);
        boolean playing = local == null && state != null && state.playing;
        double t = SystemClock.uptimeMillis() / 270.0;
        for (int i = 0; i < 16; i++) {
            float x = 35 + i * 16;
            float h = local != null ? 7 + bars[i] : playing ? (float) (23 + 40 * (1 + Math.sin(i * .79 + t)) +
                    16 * (1 + Math.sin(i * .66 - t * 1.8))) : 7f;
            p.setColor(Color.HSVToColor(new float[]{161 + i * 8, .67f, 1}));
            c.drawRoundRect(x, 163 - h, x + 10, 163, 4, 4, p);
            if (playing || peaks[i] > 1) {
                p.setColor(0xffe4e4ff);
                float top = playing ? h : 7 + peaks[i];
                c.drawRoundRect(x, 153 - top, x + 10, 156 - top, 1, 1, p);
            }
        }
        if (local != null) return;
        if (playing && isShown()) postInvalidateDelayed(60);
        else label(c, state != null && state.audio ? "等待播放" : "等待音源", 100, 17, -1, true);
    }

    private void clock(Canvas c) {
        p.setShader(new LinearGradient(0, 0, 0, 215,
            new int[]{0xff19274f, 0xff563c70, 0xffff8964}, null, Shader.TileMode.CLAMP));
        c.drawPaint(p);
        p.setShader(null);
        p.setColor(0xffffd18d);
        c.drawCircle(238, 153, 20, p);
        for (int layer = 0; layer < 2; layer++) {
            Path path = new Path();
            path.moveTo(-600, 900);
            for (int x = -600; x <= 928; x += 16) {
                float y = (float) (159 + layer * 22 + Math.sin(x * .035 + layer) * 13 +
                    Math.sin(x * .074 + layer) * 7);
                path.lineTo(x, y);
            }
            path.lineTo(928, 900);
            path.close();
            p.setColor(layer == 0 ? 0xff643d61 : 0xff25203d);
            c.drawPath(path, p);
        }
        Date now = new Date();
        day.setTimeZone(java.util.TimeZone.getDefault());
        hour.setTimeZone(java.util.TimeZone.getDefault());
        label(c, day.format(now), 43, 14, 0xffebe6fa, false);
        label(c, hour.format(now), 107, 61, -1, true);
        String detail = "手机时间预览";
        if (state != null && state.weather)
            detail = weather(state.weatherCode) + String.format(Locale.CHINA, "   %.1f °C", state.temperature / 10f);
        label(c, detail, 137, 14, -1, false);
    }

    private String weather(int code) {
        if (code == 0) return "晴";
        if (code == 1) return "晴间多云";
        if (code == 2) return "多云";
        if (code == 3) return "阴";
        if (code == 45 || code == 48) return "雾";
        if (code >= 95) return "雷雨";
        if (code >= 71 && code <= 77 || code == 85 || code == 86) return "雪";
        return "雨";
    }
}
