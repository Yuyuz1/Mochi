import Foundation
import CoreBluetooth

struct NearbyPanel: Identifiable {
    let id: UUID
    let signal: Int?
    var label: String { "Mochi · \(id.uuidString.prefix(6))" }
}

enum BluetoothIssue: Error {
    case unavailable, denied, off, failed, pairing, timeout, lost

    var message: String {
        switch self {
        case .unavailable: return "当前设备不支持低功耗蓝牙。可以改用小屏热点。"
        case .denied: return "请在系统「隐私与安全性」中允许 Mochi 使用蓝牙。"
        case .off: return "请打开系统蓝牙后重新搜索。"
        case .failed: return "连接失败。请靠近小屏，并确认其他设备已断开蓝牙。"
        case .pairing: return "未完成配对。请重新连接，在系统弹窗中输入小屏上的六位数字。"
        case .timeout: return "小屏响应超时，请重新连接。"
        case .lost: return "蓝牙连接已断开，请重新搜索并选择小屏。"
        }
    }
}

// One instance per user-initiated scan. Both CoreBluetooth delegates use the
// main queue. Never restore, reconnect or subscribe to another peripheral.
@MainActor
final class BluetoothLink: NSObject, PanelTransport {
    var onDevices: (([NearbyPanel], Bool) -> Void)?
    var onFailure: ((Error) -> Void)?
    var onPairing: (() -> Void)?

    private let serviceID = CBUUID(string: BLEMessage.service)
    private let controlID = CBUUID(string: BLEMessage.control)
    private let outputID = CBUUID(string: BLEMessage.output)
    private var manager: CBCentralManager?
    private var devices: [UUID: CBPeripheral] = [:]
    private var nearby: [UUID: NearbyPanel] = [:]
    private var peripheral: CBPeripheral?
    private var control: CBCharacteristic?
    private var output: CBCharacteristic?
    private var scanRequested = false
    private var deadline: Task<Void, Never>?
    private var opening: CheckedContinuation<Void, Error>?
    private var pending: CheckedContinuation<String, Error>?
    private var packets: [Data] = []
    private var sent = 0
    private var expected: String?
    private var reply: String?
    private var assembly = BLEAssembly()
    private var rejected = false

    func scan() {
        guard manager == nil else { return }
        scanRequested = true
        manager = CBCentralManager(delegate: self, queue: .main)
    }

    private func stopScan() {
        deadline?.cancel()
        scanRequested = false
        if manager?.isScanning == true { manager?.stopScan() }
    }

    private func publish(scanning: Bool) {
        let list = nearby.values.sorted { first, second in
            (first.signal ?? -128) > (second.signal ?? -128)
        }
        onDevices?(list, scanning)
    }

    func connect(_ id: UUID) async throws {
        guard let manager, manager.state == .poweredOn, let device = devices[id],
              peripheral == nil else { throw BluetoothIssue.failed }
        stopScan()
        peripheral = device
        device.delegate = self
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            opening = continuation
            expire(after: 15, with: BluetoothIssue.failed)
            manager.connect(device)
        }
        let greeting = try await exchange("HELLO", expect: "MOCHI ")
        guard greeting == BLEMessage.greeting else { throw PanelError.incompatible }
    }

    private func expire(after seconds: UInt64, with issue: BluetoothIssue) {
        deadline?.cancel()
        deadline = Task { [weak self] in
            do { try await Task.sleep(nanoseconds: seconds * 1_000_000_000) } catch { return }
            if !Task.isCancelled { self?.fail(issue) }
        }
    }

    private func fail(_ reason: Error) {
        let report = onFailure
        close(reason)
        report?(reason)
    }

    func close(_ reason: Error = CancellationError()) {
        stopScan()
        manager?.delegate = nil
        peripheral?.delegate = nil
        if let peripheral { manager?.cancelPeripheralConnection(peripheral) }
        manager = nil
        peripheral = nil
        control = nil
        output = nil
        devices.removeAll()
        nearby.removeAll()
        onFailure = nil
        onDevices = nil
        onPairing = nil
        opening?.resume(throwing: reason)
        opening = nil
        pending?.resume(throwing: reason)
        pending = nil
        packets.removeAll()
    }

    // A notification can arrive before the final didWriteValueFor callback.
    // Wait for both before sending the next command.
    private func exchange(_ text: String, expect prefix: String? = nil) async throws -> String {
        guard let peripheral, peripheral.state == .connected, control != nil, output?.isNotifying == true,
              pending == nil, opening == nil else { throw BluetoothIssue.lost }
        let limit = min(peripheral.maximumWriteValueLength(for: .withResponse),
                        peripheral.maximumWriteValueLength(for: .withoutResponse))
        packets = try BLEMessage.fragments(text, limit: limit)
        sent = 0
        expected = prefix
        reply = nil
        assembly = BLEAssembly()
        return try await withCheckedThrowingContinuation { continuation in
            pending = continuation
            expire(after: text.hasPrefix("PHOTO ") ? 15 : 7, with: .timeout)
            writeNext()
        }
    }

    private func writeNext() {
        guard let peripheral, let control, pending != nil else { return }
        if sent < packets.count {
            peripheral.writeValue(packets[sent], for: control, type: .withResponse)
        } else {
            finishIfReady()
        }
    }

    private func finishIfReady() {
        guard let continuation = pending, sent == packets.count,
              expected == nil || reply != nil else { return }
        deadline?.cancel()
        pending = nil
        packets.removeAll()
        if rejected {
            rejected = false
            continuation.resume(throwing: PanelError.rejected)
        } else {
            continuation.resume(returning: reply ?? "")
        }
    }

    func state() async throws -> Panel {
        let response = try await exchange("INFO", expect: "STATE ")
        return try Panel.decode(Data(response.dropFirst(6).utf8))
    }

    func showHotspot() async throws -> Panel {
        _ = try await exchange("PAIR")
        return try await state()
    }

    func changePassword(_ password: String) async throws -> HotspotPassword.Result {
        try await HotspotPassword.change(password) { line, prefix in
            try await self.exchange(line, expect: prefix)
        }
    }

    func perform(_ command: Command) async throws {
        let line = try BLEMessage.line(command)
        if case .live(_, .start) = command {
            let response = try await exchange(line, expect: "LIVE ")
            try BLEMessage.confirmLiveStart(response)
        } else if line == "PHOTO CLEAR" {
            try await photo(line, expecting: "PHOTO CLEARED")
        } else {
            _ = try await exchange(line)
        }
    }

    private func photo(_ line: String, expecting confirmation: String) async throws {
        let result = try await exchange(line, expect: "PHOTO ")
        guard result == confirmation else { throw PanelError.rejected }
    }

    func upload(_ image: PhotoPacket, progress: (Int) -> Bool) async throws -> Panel {
        try await photo("PHOTO BEGIN \(image.id)", expecting: "PHOTO OK 0")
        do {
            for offset in stride(from: 0, to: image.data.count, by: BLEMessage.photoBytes) {
                guard progress(offset) else { throw CancellationError() }
                let end = min(image.data.count, offset + BLEMessage.photoBytes)
                let payload = image.data.subdata(in: offset..<end).base64EncodedString()
                try await photo("PHOTO DATA \(offset) \(payload)", expecting: "PHOTO OK \(end)")
            }
            guard progress(image.data.count) else { throw CancellationError() }
        } catch {
            try? await photo("PHOTO CANCEL", expecting: "PHOTO CANCELED")
            throw error
        }
        try await photo("PHOTO END", expecting: "PHOTO SAVED \(image.id)")
        let saved = try await state()
        guard saved.photo, saved.photoId == image.id else { throw PanelError.unconfirmed }
        return saved
    }
}

extension BluetoothLink: @preconcurrency CBCentralManagerDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        guard central === manager else { return }
        switch central.state {
        case .poweredOn:
            guard scanRequested, !central.isScanning else { return }
            central.scanForPeripherals(withServices: [serviceID])
            deadline = Task { [weak self] in
                do { try await Task.sleep(nanoseconds: 10_000_000_000) } catch { return }
                guard !Task.isCancelled, let self, self.scanRequested else { return }
                self.stopScan()
                self.publish(scanning: false)
            }
        case .unauthorized: fail(BluetoothIssue.denied)
        case .unsupported: fail(BluetoothIssue.unavailable)
        case .poweredOff: fail(BluetoothIssue.off)
        case .resetting: fail(BluetoothIssue.lost)
        case .unknown: break
        @unknown default: fail(BluetoothIssue.unavailable)
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover device: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        guard central === manager, scanRequested else { return }
        devices[device.identifier] = device
        let value = RSSI.intValue
        nearby[device.identifier] = NearbyPanel(id: device.identifier, signal: value == 127 ? nil : value)
        publish(scanning: true)
    }

    func centralManager(_ central: CBCentralManager, didConnect device: CBPeripheral) {
        guard central === manager, device === peripheral else { return }
        device.discoverServices([serviceID])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect device: CBPeripheral, error: Error?) {
        if central === manager && device === peripheral { fail(BluetoothIssue.failed) }
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral device: CBPeripheral, error: Error?) {
        if central === manager && device === peripheral {
            fail(opening == nil ? BluetoothIssue.lost : BluetoothIssue.pairing)
        }
    }
}

extension BluetoothLink: @preconcurrency CBPeripheralDelegate {
    func peripheral(_ device: CBPeripheral, didDiscoverServices error: Error?) {
        guard device === peripheral else { return }
        guard error == nil, let service = device.services?.first(where: { $0.uuid == serviceID }) else {
            fail(PanelError.incompatible)
            return
        }
        device.discoverCharacteristics([controlID, outputID], for: service)
    }

    func peripheral(_ device: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        guard device === peripheral, service.uuid == serviceID else { return }
        guard error == nil,
              let control = service.characteristics?.first(where: { $0.uuid == controlID }),
              let output = service.characteristics?.first(where: { $0.uuid == outputID }),
              control.properties.contains([.read, .write]), output.properties.contains(.notify) else {
            fail(PanelError.incompatible)
            return
        }
        self.control = control
        self.output = output
        onPairing?()
        expire(after: 60, with: .pairing)
        device.readValue(for: control)
    }

    func peripheral(_ device: CBPeripheral, didUpdateNotificationStateFor characteristic: CBCharacteristic,
                    error: Error?) {
        guard device === peripheral, characteristic === output else { return }
        guard error == nil, characteristic.isNotifying else {
            fail(BluetoothIssue.pairing)
            return
        }
        deadline?.cancel()
        opening?.resume()
        opening = nil
    }

    func peripheral(_ device: CBPeripheral, didWriteValueFor characteristic: CBCharacteristic, error: Error?) {
        guard device === peripheral, characteristic === control, pending != nil else { return }
        guard error == nil else { fail(BluetoothIssue.lost); return }
        sent += 1
        writeNext()
    }

    func peripheral(_ device: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard device === peripheral else { return }
        guard error == nil, let data = characteristic.value else {
            fail(opening == nil ? BluetoothIssue.lost : BluetoothIssue.pairing)
            return
        }
        if characteristic === control && opening != nil {
            guard String(data: data, encoding: .ascii) == BLEMessage.greeting, let output else {
                fail(PanelError.incompatible)
                return
            }
            expire(after: 10, with: .pairing)
            device.setNotifyValue(true, for: output)
            return
        }
        guard characteristic === output else { return }
        do {
            guard let line = try assembly.consume(data) else { return }
            if line == "FOCUS ERROR" { rejected = true }
            if let expected, line.hasPrefix(expected) { reply = line }
            finishIfReady()
        } catch {
            fail(error)
        }
    }
}
