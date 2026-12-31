package com.yuyuz1.mochi;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.*;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.location.LocationManager;
import android.media.projection.MediaProjectionManager;
import android.net.*;
import android.os.*;
import android.provider.Settings;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextUtils;
import android.text.method.PasswordTransformationMethod;
import android.view.*;
import android.view.inputmethod.EditorInfo;
import android.widget.*;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.util.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import static android.content.pm.PackageManager.PERMISSION_GRANTED;
import static android.view.ViewGroup.LayoutParams.*;

public final class MainActivity extends Activity {
    private static final int BLUETOOTH = 11, PHOTO = 12, AUDIO = 13, PROJECTION = 14;
    private static final String[] PAGES = {"时钟天气", "Mochi", "自定义图片", "番茄钟", "音乐律动"};
    private static final String[] MOODS = {"乖巧", "开心", "好奇", "害羞", "惊讶", "困困"};
    private static final String[] PHASES = {"专注", "短休息", "长休息"};
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Map<String, Button> found = new LinkedHashMap<>();
    private BluetoothLeScanner scanner;
    private ScanCallback scan;
    private BleSession ble;
    private volatile int generation;
    private volatile boolean canceled;
    private boolean foreground, writing, polling, picking, crop = true, dragging;
    private Panel panel;
    private Panel.State current;
    private Bitmap original, picture;
    private int ink, paper, card, muted, soft, green, red, activePage = -1;
    private ScrollView scroll;
    private LinearLayout content, devices, detail;
    private PanelView preview;
    private TextView hint, status, light, heading, summary, progressText;
    private SeekBar slider;
    private ProgressBar progress;
    private Button search, cancel, start, configure, sendImage, erase;
    private AlertDialog passwordDialog;
    private TextView passwordStatus;
    private Button changePassword;
    private boolean changingPassword;
    private boolean resumed, microphone = Build.VERSION.SDK_INT < 29;
    private Button playback, ambient, liveButton;
    private TextView sourceHint;
    private String liveMessage;
    private Music music;
    private final Button[] pages = new Button[5], homes = new Button[3], moods = new Button[6];
    private final Runnable refresh = () -> run(null);
    private final Runnable endScan = () -> {
        stopScan();
        hint.setText(found.isEmpty() ? "未找到小屏。请确认已通电，且其他蓝牙助手已断开。" : "选择一台小屏连接。");
    };

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        boolean dark = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        ink = dark ? 0xfff5f5f6 : 0xff1f2024;
        paper = dark ? 0xff141416 : 0xfff6f6f7;
        card = dark ? 0xff212123 : 0xffffffff;
        muted = dark ? 0xffb5b5ba : 0xff63656b;
        soft = dark ? 0xff323235 : 0xffefeff1;
        green = dark ? 0xff68ddb2 : 0xff087452;
        red = dark ? 0xffff928a : 0xffad3838;
        scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(paper);
        scroll.setClipToPadding(false);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            }
            return insets;
        });
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        content = stack(false);
        content.setPadding(dp(18), dp(24), dp(18), dp(32));
        scroll.addView(content, new FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        setContentView(scroll);
        constrainWidth();
        welcome("点按搜索，仅列出附近的 Mochi 小屏。");
    }

    private void constrainWidth() {
        ViewGroup.LayoutParams lp = content.getLayoutParams();
        lp.width = getResources().getConfiguration().screenWidthDp > 600 ? dp(590) : MATCH_PARENT;
        content.setLayoutParams(lp);
    }

    @Override public void onConfigurationChanged(Configuration next) {
        super.onConfigurationChanged(next);
        constrainWidth();
    }

    @Override protected void onStart() {
        super.onStart();
        foreground = true;
        if (panel != null) schedule();
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        if (music != null) music.prepare();
    }

    @Override protected void onPause() {
        resumed = false;
        super.onPause();
    }

    @Override protected void onStop() {
        foreground = false;
        // System permission sheets can cover the activity before it receives a result.
        if (music != null && !music.awaiting) stopMusic("已离开助手，音乐律动已停止。");
        if (passwordDialog != null) passwordDialog.dismiss();
        if (scan != null) endScan.run();
        if (!picking && music == null) ui.removeCallbacks(refresh);
        super.onStop();
    }

    @Override protected void onDestroy() {
        disconnect();
        ui.removeCallbacksAndMessages(null);
        io.shutdownNow();
        super.onDestroy();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private LinearLayout stack(boolean horizontal) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(horizontal ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        return box;
    }

    private <V extends View> V add(LinearLayout parent, V v, int top) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT);
        lp.topMargin = dp(top);
        parent.addView(v, lp);
        return v;
    }

    private <V extends View> V cell(LinearLayout row, V v) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, WRAP_CONTENT, 1);
        if (row.getChildCount() > 0) lp.leftMargin = dp(6);
        row.addView(v, lp);
        return v;
    }

    private GradientDrawable surface(int color, int radius) {
        GradientDrawable result = new GradientDrawable();
        result.setColor(color);
        result.setCornerRadius(dp(radius));
        return result;
    }

    private LinearLayout section() {
        LinearLayout box = add(content, stack(false), 15);
        box.setBackground(surface(card, 21));
        box.setPadding(dp(16), dp(16), dp(16), dp(16));
        return box;
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setLineSpacing(dp(2), 1);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private TextView title(LinearLayout box, String text) {
        return add(box, label(text, 17, ink, true), 0);
    }

    private TextView note(LinearLayout box, String text) {
        return add(box, label(text, 14, muted, false), 7);
    }

    private void mark(Button b, boolean selected) {
        if (b.getBackground() != null && b.getTag() != null && b.isSelected() == selected) return;
        b.setTag(true);
        b.setSelected(selected);
        b.setTextColor(selected ? paper : ink);
        b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x44797982),
                surface(selected ? ink : soft, 13), null));
    }

    private Button button(String text, Runnable task) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(14);
        b.setAllCaps(false);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(5), dp(9), dp(5), dp(9));
        b.setElevation(0);
        b.setStateListAnimator(null);
        b.setGravity(Gravity.CENTER);
        mark(b, false);
        b.setOnClickListener(v -> task.run());
        return b;
    }

    private Button primary(LinearLayout box, String text, Runnable task) {
        Button b = add(box, button(text, task), 13);
        mark(b, true);
        return b;
    }

    private void enable(Button b, boolean enabled) {
        b.setEnabled(enabled);
        b.setAlpha(enabled ? 1 : .45f);
    }

    private void header(boolean online) {
        content.removeAllViews();
        scroll.scrollTo(0, 0);
        LinearLayout row = add(content, stack(true), 0);
        ImageView icon = new ImageView(this);
        icon.setImageResource(R.drawable.ic_mochi);
        row.addView(icon, dp(46), dp(46));
        TextView wordmark = cell(row, label("Mochi", 27, ink, true));
        wordmark.setPadding(dp(6), 0, 0, 0);
        if (online) {
            Button leave = button("断开", this::requestLeave);
            row.addView(leave, dp(74), WRAP_CONTENT);
        } else row.addView(label("v1.1.2", 13, muted, false));
    }

    private void welcome(String message) {
        header(false);
        add(content, label("连接你的小屏", 25, ink, true), 30);
        status = note(content, "选择一种连接方式。断开后需手动重新连接。");
        LinearLayout bt = section();
        title(bt, "蓝牙");
        note(bt, "首次连接时，在系统配对窗口输入小屏显示的六位数字。");
        search = primary(bt, "搜索附近的小屏", () -> {
            if (scan == null) scanDevices(); else endScan.run();
        });
        hint = note(bt, message);
        devices = add(bt, stack(false), 0);
        found.clear();
        LinearLayout wifi = section();
        title(wifi, "Wi-Fi 热点");
        note(wifi, "在系统设置中加入 Mochi- 开头的热点。若提示没有互联网，请选择保持连接，再回到这里。");
        LinearLayout row = add(wifi, stack(true), 12);
        cell(row, button("Wi-Fi 设置", () -> startActivity(new Intent(Settings.ACTION_WIFI_SETTINGS))));
        cell(row, button("连接热点", this::wifi));
        note(wifi, "仅访问小屏地址 192.168.4.1。要修改热点密码，请先通过上方蓝牙连接小屏。");
    }

    private void scanDevices() {
        String[] permissions = Build.VERSION.SDK_INT >= 31
                ? new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT}
                : new String[]{Manifest.permission.ACCESS_FINE_LOCATION};
        for (String p : permissions) {
            if (checkSelfPermission(p) != PERMISSION_GRANTED) {
                requestPermissions(permissions, BLUETOOTH);
                return;
            }
        }
        if (Build.VERSION.SDK_INT < 31 && !getSystemService(LocationManager.class).isLocationEnabled()) {
            hint.setText("此版本的 Android 需要开启系统定位才能扫描蓝牙。助手不会读取位置。");
            return;
        }
        try {
            BluetoothManager manager = getSystemService(BluetoothManager.class);
            BluetoothAdapter adapter = manager == null ? null : manager.getAdapter();
            scanner = adapter == null ? null : adapter.getBluetoothLeScanner();
            if (scanner == null) {
                hint.setText("请先开启系统蓝牙，或使用下方的 Wi-Fi 热点。");
                return;
            }
            found.clear();
            devices.removeAllViews();
            scan = new ScanCallback() {
                @Override public void onScanResult(int type, ScanResult result) {
                    if (scan != this) return;
                    try {
                        BluetoothDevice d = result.getDevice();
                        String address = d.getAddress();
                        Button b = found.get(address);
                        if (b == null) {
                            b = add(devices, button("", () -> bluetooth(d)), 10);
                            found.put(address, b);
                        }
                        String suffix = address.substring(12).replace(":", "");
                        b.setText("Mochi · " + suffix + "     " + result.getRssi() + " dBm    连接");
                        hint.setText("点按设备连接，信号数值越接近 0 越强。");
                    } catch (SecurityException denied) { scanError(); }
                }
                @Override public void onScanFailed(int code) {
                    if (scan == this) scanError();
                }
            };
            search.setText("停止搜索");
            hint.setText("正在搜索附近的小屏…");
            scanner.startScan(Collections.singletonList(new ScanFilter.Builder()
                    .setServiceUuid(new ParcelUuid(BleSession.SERVICE)).build()),
                    new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), scan);
            ui.postDelayed(endScan, 12000);
        } catch (SecurityException | IllegalStateException e) { scanError(); }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == AUDIO) {
            if (music == null || !music.awaiting) return;
            music.awaiting = false;
            if (results.length != 1 || results[0] != PERMISSION_GRANTED)
                stopMusic("未获录音权限。可在系统应用设置中授权后重试。");
            else music.prepare();
            return;
        }
        if (request != BLUETOOTH || panel != null || ble != null) return;
        boolean allowed = results.length == permissions.length && results.length > 0;
        for (int value : results) allowed &= value == PERMISSION_GRANTED;
        if (allowed) scanDevices();
        else hint.setText("未授权蓝牙搜索。可在系统应用设置中授权，或使用热点连接。");
    }

    private void scanError() {
        stopScan();
        hint.setText("无法搜索。请检查蓝牙和权限，稍后再试。");
    }

    private void stopScan() {
        ui.removeCallbacks(endScan);
        if (scan == null) return;
        ScanCallback old = scan;
        scan = null;
        try { scanner.stopScan(old); } catch (SecurityException | IllegalStateException ignored) {}
        search.setText("搜索附近的小屏");
    }

    private void requestLeave() {
        if (progress != null && progress.getVisibility() == View.VISIBLE)
            confirm("中断图片传输并断开连接？", "断开", this::leave);
        else if (changingPassword) toast("正在保存密码，请等待小屏确认。");
        else leave();
    }

    private void leave() {
        disconnect();
        welcome("已断开。点按搜索可再次连接。");
    }

    private void disconnect() {
        stopMusic(null);
        generation++;
        if (passwordDialog != null) passwordDialog.dismiss();
        changePassword = null;
        passwordStatus = null;
        changingPassword = false;
        canceled = true;
        ui.removeCallbacks(refresh);
        stopScan();
        if (ble != null) ble.close();
        ble = null;
        panel = null;
        current = null;
        activePage = -1;
        polling = writing = dragging = false;
        original = picture = null;
        progress = null;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void fail(int token, String message) {
        if (token != generation) return;
        if (changingPassword) message = "未收到改密确认。请先检查小屏上的热点信息，再手动连接。";
        disconnect();
        welcome("点按搜索，仅列出附近的 Mochi 小屏。");
        status.setTextColor(red);
        status.setText(message);
    }

    private void connecting(String text) {
        stopScan();
        header(false);
        LinearLayout group = section();
        title(group, "正在连接");
        status = note(group, text);
        add(group, button("取消", this::leave), 16);
    }

    private void bluetooth(BluetoothDevice device) {
        connecting("正在查找 Mochi 的蓝牙服务…");
        int token = ++generation;
        String error = "蓝牙连接已断开。请确认小屏已通电、配对已完成，再手动连接。";
        BleSession session = new BleSession(device, () -> ui.post(() -> fail(token, error)));
        ble = session;
        io.execute(() -> {
            try {
                session.open(getApplicationContext(), () -> ui.post(() -> {
                    if (generation == token) status.setText("若系统要求配对，请在系统窗口输入小屏上的六位数字。");
                }));
                connect(new Panel(session), token);
            } catch (Panel.Rejected e) { ui.post(() -> fail(token, e.getMessage())); }
            catch (Exception e) { ui.post(() -> fail(token, error)); }
        });
    }

    private void wifi() {
        connecting("正在通过 Wi-Fi 检查小屏…");
        int token = ++generation;
        io.execute(() -> {
            try {
                ConnectivityManager manager = getSystemService(ConnectivityManager.class);
                Network net = wifiNetwork(manager);
                if (net == null) throw new IOException("No matching Wi-Fi");
                connect(new Panel((Panel.Connection) url ->
                        (HttpURLConnection) net.openConnection(url, Proxy.NO_PROXY)), token);
            } catch (Exception e) {
                ui.post(() -> fail(token, "未能连接小屏。请加入 Mochi 热点，并选择保持连接。"));
            }
        });
    }

    @SuppressWarnings("deprecation")
    private static Network wifiNetwork(ConnectivityManager manager) {
        // The default network can remain cellular even while connected to a local-only AP.
        for (Network n : manager.getAllNetworks()) {
            NetworkCapabilities caps = manager.getNetworkCapabilities(n);
            LinkProperties links = manager.getLinkProperties(n);
            if (caps == null || links == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue;
            for (LinkAddress addr : links.getLinkAddresses())
                if (addr.getAddress().getHostAddress().startsWith("192.168.4.")) return n;
        }
        return null;
    }

    private void connect(Panel link, int token) throws Exception {
        if (generation != token) return;
        Panel.State state = link.state();
        ui.post(() -> {
            if (generation != token) return;
            panel = link;
            dashboard(state);
            update(state);
            schedule();
        });
    }

    private void dashboard(Panel.State state) {
        header(true);
        status = note(content, (ble == null ? "Wi-Fi 热点" : "蓝牙") + "  ·  已连接");
        status.setTextColor(green);
        LinearLayout group = section();
        heading = title(group, "当前画面");
        preview = add(group, new PanelView(this), 12);
        preview.getLayoutParams().height = dp(195);
        for (int i = 0; i < pages.length; ) {
            LinearLayout row = add(group, stack(true), 7);
            int end = i == 0 ? 3 : 5;
            while (i < end) {
                int page = i++;
                pages[page] = cell(row, button(PAGES[page], () -> {
                    if (writing) return;
                    if (page != 4) stopMusic(null);
                    run(p -> p.mode(page));
                }));
            }
        }
        detail = section();
        LinearLayout settings = section();
        light = title(settings, "屏幕亮度");
        slider = add(settings, new SeekBar(this), 8);
        slider.setContentDescription("屏幕亮度");
        slider.setMax(100);
        slider.setMinimumHeight(dp(48));
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int level, boolean user) {
                light.setText("屏幕亮度   " + level + "%");
                if (user && !dragging) run(p -> p.brightness(level));
            }
            @Override public void onStartTrackingTouch(SeekBar b) { dragging = true; }
            @Override public void onStopTrackingTouch(SeekBar b) {
                dragging = false;
                int level = b.getProgress();
                run(p -> p.brightness(level));
            }
        });
        add(settings, label("开机显示", 17, ink, true), 10);
        LinearLayout homeRow = add(settings, stack(true), 11);
        for (int i = 0; i < 3; i++) {
            int page = i;
            homes[i] = cell(homeRow, button(PAGES[i], () -> run(p -> p.home(page))));
        }
        note(settings, "只影响下次开机，不会切换当前画面。");

        LinearLayout wifi = section();
        title(wifi, "Wi-Fi 热点");
        if (ble == null) {
            note(wifi, "修改热点密码需要加密蓝牙连接。请断开后搜索 Mochi，选择小屏，再回到这里。");
            add(wifi, button("断开并返回连接页", this::requestLeave), 12);
            return;
        }
        passwordStatus = note(wifi, state.apKey ? "密码通过加密蓝牙发送，仅保存在小屏上。"
                : "请将小屏固件更新至 v1.1.1 或更高版本，再通过蓝牙修改热点密码。");
        LinearLayout actions = add(wifi, stack(true), 12);
        cell(actions, button("在小屏上查看", () -> run(Panel::showHotspot)));
        if (state.apKey) changePassword = cell(actions, button("修改热点密码", this::editPassword));
    }

    private EditText passwordField(LinearLayout form, String hint, int action) {
        EditText field = add(form, new EditText(this), 8);
        field.setHint(hint);
        field.setSingleLine(true);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        field.setImeOptions(action | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        field.setSaveEnabled(false);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        return field;
    }

    private void editPassword() {
        if (writing || ble == null || !current.apKey || passwordDialog != null) return;
        int token = generation;
        ScrollView box = new ScrollView(this);
        LinearLayout form = stack(false);
        form.setPadding(dp(24), dp(8), dp(24), dp(2));
        box.addView(form);
        note(form, "使用 8–63 位英文字母、数字或半角符号，不含空格。修改后，已连接热点的设备需用新密码重新连接。");
        EditText first = passwordField(form, "新密码", EditorInfo.IME_ACTION_NEXT);
        EditText second = passwordField(form, "确认新密码", EditorInfo.IME_ACTION_DONE);
        LinearLayout actions = add(form, stack(true), 8);
        CheckBox reveal = cell(actions, new CheckBox(this));
        reveal.setText("显示密码");
        cell(actions, button("清空", () -> {
            first.getText().clear();
            second.getText().clear();
            reveal.setChecked(false);
            first.requestFocus();
        }));
        reveal.setOnCheckedChangeListener((view, show) -> {
            for (EditText field : new EditText[]{first, second}) {
                field.setTransformationMethod(show ? null : PasswordTransformationMethod.getInstance());
                field.setSelection(field.length());
            }
        });
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("修改热点密码")
                .setView(box).setNegativeButton("取消", null).setPositiveButton("保存", null).create();
        passwordDialog = dialog;
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        dialog.setOnDismissListener(v -> {
            first.getText().clear();
            second.getText().clear();
            passwordDialog = null;
        });
        dialog.setOnShowListener(v -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(btn -> {
            if (token != generation || writing) return;
            if (!Panel.validPassword(first.getText())) {
                first.requestFocus();
                first.setError("请输入 8–63 位半角可见字符，不含空格");
                return;
            }
            if (!TextUtils.equals(first.getText(), second.getText())) {
                second.requestFocus();
                second.setError("两次输入的密码不一致");
                return;
            }
            String password = first.getText().toString();
            dialog.dismiss();
            changingPassword = true;
            passwordStatus.setTextColor(muted);
            passwordStatus.setText("正在保存密码…");
            run(p -> {
                try {
                    boolean changed = p.setHotspotPassword(password);
                    ui.post(() -> passwordResult(token, true, changed
                            ? "密码已更新。请使用新密码重新加入热点。"
                            : "密码与当前相同，无需重新连接。"));
                } catch (Panel.Rejected e) {
                    ui.post(() -> passwordResult(token, false, e.getMessage()));
                }
            });
        }));
        dialog.show();
    }

    private void passwordResult(int token, boolean success, String message) {
        if (generation != token) return;
        changingPassword = false;
        passwordStatus.setTextColor(success ? green : red);
        passwordStatus.setText(message);
    }

    private void page(int mode) {
        detail.removeAllViews();
        progress = null;
        switch (mode) {
            case 0:
                title(detail, "时间与天气");
                summary = note(detail, "");
                primary(detail, "同步手机时间和时区", () -> run(Panel::syncTime));
                note(detail, "时间预览取自手机。天气由 Windows 助手更新，超过一小时后隐藏。");
                break;
            case 1:
                title(detail, "选择表情");
                for (int i = 0; i < moods.length;) {
                    LinearLayout row = add(detail, stack(true), 8);
                    for (int j = 0; j < 3; j++) {
                        int face = i++;
                        moods[face] = cell(row, button(MOODS[face], () -> run(p -> p.face(face))));
                    }
                }
                note(detail, "小屏将循环播放所选表情，并在断电后记住它。");
                break;
            case 2:
                title(detail, "自定义图片");
                summary = note(detail, "");
                LinearLayout actions = add(detail, stack(true), 10);
                cell(actions, button("选择图片", this::pick));
                Button fit = cell(actions, button(crop ? "裁切铺满" : "完整显示", () -> {}));
                fit.setOnClickListener(v -> {
                    if (writing) return;
                    crop = !crop;
                    fit.setText(crop ? "裁切铺满" : "完整显示");
                    prepare();
                });
                sendImage = primary(detail, "上传到小屏", this::upload);
                progressText = note(detail, "");
                progress = add(detail, new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal), 7);
                cancel = add(detail, button("取消上传", () -> {
                    canceled = true;
                    progressText.setText("正在取消…");
                    enable(cancel, false);
                }), 8);
                uploading(false);
                erase = add(detail, button("清除小屏上的图片", () -> {
                    if (writing) return;
                    confirm("清除小屏上保存的图片？", "清除", () -> run(Panel::clearPhoto));
                }), 8);
                erase.setTextColor(red);
                note(detail, "只保存一张静态图片。上传将替换原图。可点按显示方式切换裁切或留边。");
                break;
            case 3:
                title(detail, "番茄钟");
                summary = note(detail, "");
                LinearLayout timer = add(detail, stack(true), 12);
                start = cell(timer, button("开始", () -> {
                    String action = current.running() ? "pause" : "start";
                    run(p -> p.timer(action));
                }));
                mark(start, true);
                cell(timer, button("跳过", () -> run(p -> p.timer("skip"))));
                cell(timer, button("重置", () -> {
                    if (writing) return;
                    confirm("重置当前计时并清空完成轮数？", "重置", () -> run(p -> p.timer("reset")));
                }));
                configure = add(detail, button("设置时长", this::durations), 8);
                note(detail, "每完成 4 轮专注进入长休息。每段结束后手动开始下一段。计时或暂停时请先重置再修改时长。");
                break;
            case 4:
                title(detail, "音乐律动");
                summary = note(detail, "");
                LinearLayout sources = add(detail, stack(true), 10);
                if (Build.VERSION.SDK_INT >= 29)
                    playback = cell(sources, button("手机播放", () -> selectSource(false)));
                ambient = cell(sources, button("麦克风", () -> selectSource(true)));
                sourceHint = note(detail, "");
                liveButton = primary(detail, "开始律动", this::toggleMusic);
                note(detail, "手机在本地分析声音，只向小屏发送 16 个频段的强度，不保存录音。离开此画面或将助手切到后台会停止。");
                break;
        }
    }

    private void update(Panel.State state) {
        if (music != null && (state.mode != 4 || state.live == null
                || (music.started && !music.id.equals(state.live))
                || (!state.live.isEmpty() && !music.id.equals(state.live))))
            stopMusic("小屏已切换画面或音源，本机律动已停止。");
        current = state;
        if (changePassword != null) enable(changePassword, state.apKey && !writing);
        if (state.mode != activePage) {
            activePage = state.mode;
            page(activePage);
        }
        heading.setText("当前画面  ·  " + PAGES[activePage]);
        preview.update(activePage, state, picture);
        for (int i = 0; i < pages.length; i++) mark(pages[i], i == activePage);
        for (int i = 0; i < homes.length; i++) mark(homes[i], i == state.home);
        if (!dragging) {
            light.setText("屏幕亮度   " + state.brightness + "%");
            slider.setProgress(state.brightness);
        }
        switch (activePage) {
            case 0:
                summary.setText((state.time ? "小屏已校时" : "小屏尚未校时")
                        + (state.weather ? "  ·  天气已更新" : "  ·  暂无天气"));
                break;
            case 1:
                for (int i = 0; i < moods.length; i++) mark(moods[i], i == state.face);
                break;
            case 2:
                summary.setText(!state.storage ? "小屏存储不可用" :
                        state.photo ? "小屏已保存一张图片" : "小屏还没有图片");
                enable(sendImage, picture != null && state.storage && !writing);
                enable(erase, state.photo && state.storage && !writing);
                break;
            case 3:
                int[] times = state.times;
                summary.setText("专注 " + times[0] + " 分钟   ·   短休 " + times[1]
                        + " 分钟   ·   长休 " + times[2] + " 分钟");
                start.setText(state.running() ? "暂停" : state.paused() ? "继续" : "开始");
                enable(configure, !state.running() && !state.paused());
                break;
            case 4:
                musicControls();
                break;
        }
    }

    private void selectSource(boolean mic) {
        if (music != null) return;
        microphone = mic;
        liveMessage = null;
        musicControls();
    }

    private void musicControls() {
        if (activePage != 4) return;
        boolean supported = current.live != null;
        boolean busy = supported && !current.live.isEmpty() && music == null;
        if (playback != null) {
            mark(playback, !microphone);
            enable(playback, supported && music == null);
        }
        mark(ambient, microphone);
        enable(ambient, supported && music == null);
        liveButton.setText(music == null ? "开始律动" : music.started ? "停止律动" : "取消");
        enable(liveButton, music != null || (supported && !busy && !writing));
        sourceHint.setText(microphone
                ? "采集周围声音。请用扬声器播放音乐，耳机里的声音通常无法拾取。"
                : "先让音乐在后台播放，回到这里开始。请按系统提示授权录音和屏幕共享，助手不会读取画面。若播放器禁止采集，可改用麦克风。");
        if (!supported) summary.setText("请将小屏固件更新至 v1.1.2 或更高版本。当前仅可切换画面。");
        else if (music != null) summary.setText(!music.started ? "正在准备音源…"
                : current.playing ? "本机律动中" : "正在传送频谱 · 等待声音");
        else if (busy) summary.setText("小屏正在接收频谱，当前音源停止后可再次开始。");
        else if (liveMessage != null) summary.setText(liveMessage);
        else summary.setText(current.audio ? "电脑正在提供频谱，开始后将使用手机。" : "选择手机音源，或由 Windows 助手提供频谱。");
    }

    private void toggleMusic() {
        if (music != null) {
            stopMusic("已停止本机律动。");
            return;
        }
        if (!resumed || writing || current.live == null || !current.live.isEmpty()) return;
        liveMessage = null;
        music = new Music();
        musicControls();
        music.prepare();
        schedule();
    }

    private void stopMusic(String message) {
        Music previous = music;
        music = null;
        liveMessage = message;
        if (previous == null) return;
        previous.close();
        preview.levels(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        musicControls();
        // A fresh poll reflects release of the previous session before another start.
        if (foreground && !writing && !polling) {
            ui.removeCallbacks(refresh);
            ui.postDelayed(refresh, 200);
        }
    }

    /** Each explicit start owns one receiver. Audio callbacks replace one snapshot,
     * and the panel's serial worker sends at most one frame at a time. */
    private final class Music extends ResultReceiver implements Runnable {
        final String id = UUID.randomUUID().toString().substring(0, 8);
        final Panel link = panel;
        boolean awaiting, capturing, started, sending;
        volatile boolean closed;
        volatile byte[] latest;
        volatile long lastRead;
        private byte[] sent, shown;
        private boolean acquired; // accessed on the serial worker only
        private AudioInput recorder;
        private Intent grant;
        private final Runnable timeout = () -> {
            if (!closed && !capturing) stopMusic("授权已超时，请重新开始。");
        };

        Music() {
            super(null);
            // A sheet left open in the background must not keep polling the panel forever.
            ui.postDelayed(timeout, 120000);
        }

        void prepare() {
            if (!resumed || awaiting || capturing || closed) return;
            try {
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PERMISSION_GRANTED) {
                    awaiting = true;
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, AUDIO);
                    return;
                }
                if (!microphone && grant == null) {
                    awaiting = true;
                    startActivityForResult(getSystemService(MediaProjectionManager.class)
                            .createScreenCaptureIntent(), PROJECTION);
                    return;
                }
                capturing = true;
                ui.removeCallbacks(timeout);
                lastRead = SystemClock.elapsedRealtime();
                if (microphone) recorder = new AudioInput(null, this);
                else {
                    Intent service = new Intent(MainActivity.this, PlaybackService.class)
                            .putExtra(PlaybackService.GRANT, grant).putExtra(PlaybackService.RECEIVER, this);
                    grant = null; // consent is single-use
                    startForegroundService(service);
                }
                getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                ui.post(this);
            } catch (RuntimeException denied) {
                stopMusic("无法启动采集，请检查系统权限或更换音源。");
            }
        }

        @Override protected void onReceiveResult(int result, Bundle data) {
            if (closed) return;
            if (result == AudioInput.LEVELS) {
                latest = data.getByteArray(AudioInput.BANDS);
                lastRead = SystemClock.elapsedRealtime();
            } else ui.post(() -> {
                if (!closed) stopMusic(result == AudioInput.STOPPED ? "系统已停止共享。"
                        : "音源不可用，请检查录音权限、其他录音应用或更换音源。");
            });
        }

        @Override public void run() {
            if (closed) return;
            if (SystemClock.elapsedRealtime() - lastRead > (latest == null ? 5000 : 2200)) {
                stopMusic("未能读取声音，请检查音源后重试。");
                return;
            }
            byte[] frame = latest;
            if (frame != null && frame != shown) {
                preview.levels(frame);
                shown = frame;
            }
            if (frame != null && frame != sent && !sending) {
                sending = true;
                io.execute(this::transmit);
            }
            ui.postDelayed(this, 50);
        }

        private void transmit() {
            if (closed) return;
            try {
                if (!acquired) {
                    link.startLive(id);
                    acquired = true;
                }
                if (closed) return;
                byte[] frame = latest;
                link.levels(id, frame);
                ui.post(() -> {
                    if (closed) return;
                    sent = frame;
                    sending = false;
                    if (!started) {
                        started = true;
                        musicControls();
                    }
                });
            } catch (Exception e) {
                ui.post(() -> {
                    if (!closed) stopMusic(e instanceof Panel.Rejected ? e.getMessage()
                            : "频谱传输中断，请确认连接后重试。");
                });
            }
        }

        void close() {
            closed = true;
            ui.removeCallbacks(this);
            ui.removeCallbacks(timeout);
            if (recorder != null) recorder.close();
            if (capturing && !microphone) stopService(new Intent(MainActivity.this, PlaybackService.class));
            io.execute(() -> {
                // If START overlapped a cancellation, release its session as well.
                if (acquired) try { link.stopLive(id); }
                catch (Exception ignored) { /* The firmware also expires stalled sessions. */ }
            });
        }
    }

    private void durations() {
        if (writing) return;
        LinearLayout form = stack(false);
        form.setPadding(dp(24), dp(12), dp(24), dp(2));
        EditText[] values = new EditText[3];
        for (int i = 0; i < 3; i++) {
            LinearLayout row = add(form, stack(true), 5);
            cell(row, label(PHASES[i] + "   1–" + Panel.MAX_MINUTES[i] + " 分钟", 15, ink, false));
            EditText number = values[i] = new EditText(this);
            number.setInputType(InputType.TYPE_CLASS_NUMBER);
            number.setFilters(new InputFilter[]{new InputFilter.LengthFilter(2)});
            number.setContentDescription(PHASES[i] + "分钟");
            number.setText(String.valueOf(current.times[i]));
            number.setSelectAllOnFocus(true);
            row.addView(number, dp(75), WRAP_CONTENT);
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("设置番茄钟时长")
                .setView(form).setNegativeButton("取消", null).setPositiveButton("保存", null).create();
        int token = generation;
        dialog.setOnShowListener(v -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(btn -> {
            int[] result = new int[3];
            for (int i = 0; i < 3; i++) {
                try { result[i] = Integer.parseInt(values[i].getText().toString()); }
                catch (NumberFormatException ignored) {}
                if (result[i] < 1 || result[i] > Panel.MAX_MINUTES[i]) {
                    values[i].setError("请输入 1 到 " + Panel.MAX_MINUTES[i]);
                    return;
                }
            }
            dialog.dismiss();
            if (generation == token) run(p -> p.configure(result));
        }));
        dialog.show();
    }

    private void confirm(String title, String action, Runnable task) {
        int token = generation;
        new AlertDialog.Builder(this).setTitle(title).setNegativeButton("取消", null)
                .setPositiveButton(action, (d, i) -> { if (generation == token) task.run(); }).show();
    }

    private void pick() {
        if (writing) return;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("image/*").putExtra(Intent.EXTRA_MIME_TYPES,
                        new String[]{"image/jpeg", "image/png", "image/webp"});
        picking = true;
        try { startActivityForResult(intent, PHOTO); }
        catch (android.content.ActivityNotFoundException missing) {
            picking = false;
            toast("找不到系统文件选择器。");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PROJECTION) {
            if (music == null || !music.awaiting || microphone) return;
            music.awaiting = false;
            if (result != RESULT_OK || data == null) stopMusic("未授权采集手机播放的声音。可选用麦克风。");
            else {
                music.grant = data;
                music.prepare();
            }
            return;
        }
        if (request != PHOTO) return;
        picking = false;
        if (result != RESULT_OK || data == null || data.getData() == null || panel == null) return;
        int token = generation;
        Uri uri = data.getData();
        io.execute(() -> {
            try {
                ImageDecoder.Source source = ImageDecoder.createSource(getContentResolver(), uri);
                Bitmap image = ImageDecoder.decodeBitmap(source, (decoder, info, src) -> {
                    int w = info.getSize().getWidth(), h = info.getSize().getHeight();
                    if (w < 1 || h < 1 || (long) w * h > 120000000)
                        throw new IllegalArgumentException("Unsupported dimensions");
                    decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                    decoder.setTargetColorSpace(ColorSpace.get(ColorSpace.Named.SRGB));
                    float scale = Math.min(1, 1600f / Math.max(w, h));
                    decoder.setTargetSize(Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)));
                });
                ui.post(() -> {
                    if (token != generation) return;
                    original = image;
                    prepare();
                });
            } catch (Exception | OutOfMemoryError e) {
                ui.post(() -> { if (token == generation) toast("无法读取图片，请换用较小的 JPG、PNG 或 WebP。"); });
            }
        });
    }

    private void prepare() {
        if (original == null) return;
        picture = Bitmap.createBitmap(240, 240, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(picture);
        canvas.drawColor(0xff101522);
        float sx = 240f / original.getWidth(), sy = 240f / original.getHeight();
        float scale = crop ? Math.max(sx, sy) : Math.min(sx, sy);
        float w = original.getWidth() * scale, h = original.getHeight() * scale;
        canvas.drawBitmap(original, null, new RectF(120 - w / 2, 120 - h / 2, 120 + w / 2, 120 + h / 2),
                new Paint(Paint.FILTER_BITMAP_FLAG));
        update(current);
    }

    private void uploading(boolean active) {
        int visibility = active ? View.VISIBLE : View.GONE;
        progressText.setVisibility(visibility);
        progress.setVisibility(visibility);
        cancel.setVisibility(visibility);
        if (active) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            progress.setProgress(0);
            progressText.setText("正在准备上传…");
            enable(cancel, true);
            enable(sendImage, false);
            enable(erase, false);
        } else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void upload() {
        if (picture == null || writing) return;
        int[] pixels = new int[240 * 240];
        picture.getPixels(pixels, 0, 240, 0, 0, 240, 240);
        canceled = false;
        uploading(true);
        int token = generation;
        run(p -> {
            boolean saved = p.upload(Panel.rgb565(pixels), (written, size) -> {
                int value = 100 * written / size;
                ui.post(() -> {
                    if (token != generation || progress == null || canceled) return;
                    progress.setProgress(value);
                    progressText.setText(value == 100 ? "正在保存并校验…" : "正在上传   " + value + "%");
                    if (value == 100) enable(cancel, false);
                });
                return !canceled && generation == token;
            });
            ui.post(() -> {
                if (token == generation) toast(saved ? "图片已保存到小屏" : "已取消上传");
            });
        });
    }

    private void schedule() {
        ui.removeCallbacks(refresh);
        if (panel != null && !writing && (foreground || picking || music != null))
            ui.postDelayed(refresh, music != null || (current.running() && activePage == 3) ? 1000 : 3000);
    }

    private interface Action { void send(Panel link) throws Exception; }

    private void run(Action command) {
        if (panel == null || writing || (command == null && polling)) return;
        ui.removeCallbacks(refresh);
        int token = generation;
        Panel link = panel;
        if (command == null) polling = true;
        else {
            writing = true;
            if (changePassword != null) enable(changePassword, false);
        }
        io.execute(() -> {
            if (generation != token) return;
            try {
                if (command != null) command.send(link);
                Panel.State next = link.state();
                ui.post(() -> {
                    if (generation != token) return;
                    if (command == null) polling = false;
                    else {
                        writing = false;
                        if (progress != null) uploading(false);
                    }
                    if (!writing) update(next);
                    schedule();
                });
            } catch (Panel.Rejected e) {
                ui.post(() -> {
                    if (generation != token) return;
                    if (command == null) polling = false;
                    else {
                        writing = false;
                        if (progress != null) uploading(false);
                    }
                    if (!writing) update(current);
                    toast(e.getMessage());
                    schedule();
                });
            } catch (Exception e) {
                ui.post(() -> fail(token, ble != null ? "蓝牙未响应。请检查小屏并手动重新连接。"
                        : "小屏未响应。请检查 Wi-Fi 热点并手动重新连接。"));
            }
        });
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
