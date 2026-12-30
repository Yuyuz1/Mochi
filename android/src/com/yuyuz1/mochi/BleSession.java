package com.yuyuz1.mochi;

import android.bluetooth.*;
import android.content.Context;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

/**
 * Exactly one user-selected GATT session. All operations are serialized on a worker.
 * Android owns the passkey dialog and any saved bond. No passkey enters the app.
 */
final class BleSession extends BluetoothGattCallback implements Panel.Radio, AutoCloseable {
    static final UUID SERVICE = UUID.fromString("7a2e4a30-6383-47a8-9a8b-090b9c69de22");
    private static final UUID RX = UUID.fromString("7a2e4a34-6383-47a8-9a8b-090b9c69de22");
    private static final UUID TX = UUID.fromString("7a2e4a35-6383-47a8-9a8b-090b9c69de22");
    private static final UUID CCC = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private static final int CONNECT = 1, DISCOVER = 2, MTU = 3, AUTH = 4, SUBSCRIBE = 5, WRITE = 6;
    private static final int MESSAGE = 7, CLOSED = 8;

    private final BluetoothDevice device;
    private final Runnable onLost;
    private final ArrayBlockingQueue<Event> events = new ArrayBlockingQueue<>(32);
    private final Frames frames = new Frames();
    private volatile boolean closed, lost;
    private BluetoothGatt client;
    private BluetoothGattCharacteristic rx;
    private int mtu = 23;
    private String reply, expected, rejected;

    private static final class Event {
        final int kind, status;
        final String value;
        Event(int kind, int status, String value) {
            this.kind = kind;
            this.status = status;
            this.value = value;
        }
    }

    BleSession(BluetoothDevice device, Runnable onLost) {
        this.device = device;
        this.onLost = onLost;
    }

    private void failure() {
        if (closed || lost) return;
        lost = true;
        events.clear();
        events.offer(new Event(CLOSED, -1, null));
        onLost.run();
    }

    private void event(int kind, int status, String value) {
        if (!closed && !lost && !events.offer(new Event(kind, status, value))) failure();
    }

    @Override public void onConnectionStateChange(BluetoothGatt gatt, int status, int state) {
        if (status != BluetoothGatt.GATT_SUCCESS || state == BluetoothProfile.STATE_DISCONNECTED) failure();
        else if (state == BluetoothProfile.STATE_CONNECTED) event(CONNECT, status, null);
    }

    @Override public void onServicesDiscovered(BluetoothGatt gatt, int status) {
        event(DISCOVER, status, null);
    }

    @Override public void onMtuChanged(BluetoothGatt gatt, int size, int status) {
        event(MTU, status, String.valueOf(size));
    }

    @Override public void onCharacteristicRead(BluetoothGatt gatt,
            BluetoothGattCharacteristic ch, byte[] value, int status) {
        if (RX.equals(ch.getUuid())) event(AUTH, status,
                value == null ? "" : new String(value, StandardCharsets.US_ASCII));
    }

    @SuppressWarnings("deprecation")
    @Override public void onCharacteristicRead(BluetoothGatt gatt,
            BluetoothGattCharacteristic ch, int status) {
        onCharacteristicRead(gatt, ch, ch.getValue(), status);
    }

    @Override public void onDescriptorWrite(BluetoothGatt gatt, BluetoothGattDescriptor d, int status) {
        if (CCC.equals(d.getUuid())) event(SUBSCRIBE, status, null);
    }

    @Override public void onCharacteristicWrite(BluetoothGatt gatt,
            BluetoothGattCharacteristic ch, int status) {
        if (RX.equals(ch.getUuid())) event(WRITE, status, null);
    }

    @Override public void onCharacteristicChanged(BluetoothGatt gatt,
            BluetoothGattCharacteristic ch, byte[] data) {
        if (!TX.equals(ch.getUuid())) return;
        try {
            String message = frames.accept(data);
            if (message != null) event(MESSAGE, 0, message);
        } catch (IOException e) { failure(); }
    }

    @SuppressWarnings("deprecation")
    @Override public void onCharacteristicChanged(BluetoothGatt gatt, BluetoothGattCharacteristic ch) {
        onCharacteristicChanged(gatt, ch, ch.getValue());
    }

    private Event await(int kind, int timeout) throws IOException {
        long end = SystemClock.elapsedRealtime() + timeout;
        while (!closed && !lost) {
            long left = end - SystemClock.elapsedRealtime();
            Event e;
            try { e = left <= 0 ? null : events.poll(left, TimeUnit.MILLISECONDS); }
            catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IOException("Interrupted", interrupted);
            }
            if (e == null || e.kind == CLOSED) break;
            if (e.kind == MESSAGE) {
                // A notification can legally precede the GATT write acknowledgement.
                if ("FOCUS ERROR".equals(e.value)) rejected = "请先重置正在运行或暂停的番茄钟。";
                else if ("PHOTO ERROR".equals(e.value)) rejected = "小屏拒绝了图片操作，请稍后重试。";
                else if (expected != null && e.value.startsWith(expected)) reply = e.value;
                if (kind == MESSAGE && (reply != null || rejected != null)) return e;
            } else if (e.kind == kind) {
                if (e.status != BluetoothGatt.GATT_SUCCESS && kind != MTU)
                    throw new IOException("Bluetooth operation failed: " + kind + "/" + e.status);
                return e;
            }
        }
        throw new IOException("Bluetooth connection lost or timed out");
    }

    @SuppressWarnings("deprecation")
    void open(Context context, Runnable pairing) throws IOException {
        synchronized (this) {
            if (closed) throw new IOException("Canceled");
            client = device.connectGatt(context, false, this, BluetoothDevice.TRANSPORT_LE,
                    BluetoothDevice.PHY_LE_1M_MASK, new Handler(Looper.getMainLooper()));
        }
        if (client == null) throw new IOException("Bluetooth unavailable");
        await(CONNECT, 12000);
        if (!client.discoverServices()) throw new IOException("Cannot discover services");
        await(DISCOVER, 12000);
        BluetoothGattService service = client.getService(SERVICE);
        if (service == null || (rx = service.getCharacteristic(RX)) == null
                || service.getCharacteristic(TX) == null)
            throw new Panel.Rejected("此小屏缺少手机蓝牙服务。请先更新至 v1.1.0 固件，或使用热点。");
        BluetoothGattCharacteristic tx = service.getCharacteristic(TX);
        if (client.requestMtu(247)) {
            Event event = await(MTU, 7000);
            if (event.status == BluetoothGatt.GATT_SUCCESS) mtu = Math.max(23, Integer.parseInt(event.value));
        }
        pairing.run();
        if (!client.readCharacteristic(rx)) throw new IOException("Cannot start pairing");
        if (!"MOCHI 4".equals(await(AUTH, 60000).value))
            throw new Panel.Rejected("未能确认 Mochi 的协议版本。请检查固件。");
        BluetoothGattDescriptor descriptor = tx.getDescriptor(CCC);
        if (descriptor == null || !client.setCharacteristicNotification(tx, true))
            throw new IOException("Cannot enable notifications");
        byte[] notify = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE;
        boolean accepted = Build.VERSION.SDK_INT >= 33
                ? client.writeDescriptor(descriptor, notify) == BluetoothStatusCodes.SUCCESS
                : descriptor.setValue(notify) && client.writeDescriptor(descriptor);
        if (!accepted) throw new IOException("Cannot subscribe");
        await(SUBSCRIBE, 10000);
        if (!"MOCHI 4".equals(exchange("HELLO", "MOCHI ")))
            throw new Panel.Rejected("小屏返回了未知协议。请检查固件。");
    }

    @SuppressWarnings("deprecation")
    @Override public String exchange(String command, String expect) throws IOException {
        reply = null;
        expected = expect;
        rejected = null;
        for (byte[] frame : Frames.encode(command, mtu)) {
            if (lost || closed) throw new IOException("Disconnected");
            boolean accepted;
            if (Build.VERSION.SDK_INT >= 33) {
                accepted = client.writeCharacteristic(rx, frame,
                        BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == BluetoothStatusCodes.SUCCESS;
            } else {
                rx.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT);
                accepted = rx.setValue(frame) && client.writeCharacteristic(rx);
            }
            if (!accepted) throw new IOException("Cannot send");
            await(WRITE, 5500);
        }
        if (expected != null && reply == null && rejected == null) await(MESSAGE, 6500);
        if (rejected != null) throw new Panel.Rejected(rejected);
        return reply;
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed = true;
        events.clear();
        events.offer(new Event(CLOSED, -1, null));
        if (client == null) return;
        try { client.disconnect(); } catch (SecurityException ignored) {}
        try { client.close(); } catch (SecurityException ignored) {}
    }
}
