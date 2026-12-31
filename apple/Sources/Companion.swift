import SwiftUI

@MainActor
final class Companion: ObservableObject {
    enum Stage: Equatable {
        case idle, scanning, results, connecting, pairing, connected
    }

    @Published private(set) var panel: Panel?
    @Published private(set) var stage = Stage.idle
    @Published private(set) var devices: [NearbyPanel] = []
    @Published private(set) var writing = false
    @Published private(set) var savingPassword = false
    @Published private(set) var progress: Int?
    @Published private(set) var cancelled = false
    @Published private(set) var detail: String?
    @Published private(set) var notice: String?
    @Published var page: Page = .face {
        didSet { if page != .music { stopMusic() } }
    }
    @Published private(set) var music: MusicSource?
    @Published private(set) var streaming = false

    private var transport: (any PanelTransport)?
    private var bluetooth: BluetoothLink?
    private var revision = 0
    private var polling: Task<Void, Never>?
    private var refreshing: Task<Void, Never>?
    private var operation: Task<Void, Never>?
    private var noticeTask: Task<Void, Never>?
    private var queued: Task<Void, Never>?
    private var musicTask: Task<Void, Never>?
    private var liveID: String?
    private var frameBusy = false

    var ready: Bool { panel != nil && !writing && (music == nil || streaming) }
    var usingBluetooth: Bool { stage == .connected && bluetooth != nil }
    var status: String {
        switch stage {
        case .idle: return "未连接"
        case .scanning: return "搜索中"
        case .results: return "选择设备"
        case .connecting: return "连接中"
        case .pairing: return "等待配对"
        case .connected: return bluetooth == nil ? "Wi-Fi 已连接" : "蓝牙已连接"
        }
    }

    private func inform(_ text: String) {
        notice = text
        noticeTask?.cancel()
        noticeTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            if !Task.isCancelled { self?.notice = nil }
        }
    }

    func disconnect() {
        stopMusic()
        revision += 1
        polling?.cancel()
        refreshing?.cancel()
        operation?.cancel()
        noticeTask?.cancel()
        polling = nil
        refreshing = nil
        operation = nil
        queued = nil
        frameBusy = false
        bluetooth?.close()
        bluetooth = nil
        transport = nil
        devices = []
        panel = nil
        writing = false
        savingPassword = false
        progress = nil
        cancelled = false
        notice = nil
        detail = nil
        stage = .idle
    }

    private func report(_ error: Error) {
        if savingPassword {
            if case PanelError.rejected = error {
                inform("小屏未接受新密码，请在小屏上核对热点信息。")
            } else {
                disconnect()
                detail = "未能确认新密码是否已保存。请重新连接蓝牙，在小屏上查看热点密码。"
            }
            return
        }
        switch error {
        case is CancellationError:
            inform("已取消上传")
        case PanelError.invalid:
            inform("请检查本机时间或所选数值。")
        case PanelError.rejected where panel != nil:
            inform("小屏未接受操作，请检查当前状态后重试。")
        default:
            let reason: String
            switch error {
            case let issue as BluetoothIssue: reason = issue.message
            case PanelError.incompatible: reason = "未找到兼容的 Mochi 小屏，请确认已升级到 1.1.0 或更高版本固件。"
            case PanelError.unconfirmed: reason = "未收到图片保存结果，请先查看小屏。"
            default: reason = "无法访问小屏。请加入 Mochi 热点，允许本地网络访问后重试。"
            }
            disconnect()
            detail = reason
        }
    }

    func scan() {
        disconnect()
        let link = BluetoothLink()
        bluetooth = link
        stage = .scanning
        link.onDevices = { [weak self] devices, scanning in
            self?.devices = devices
            self?.stage = scanning ? .scanning : .results
        }
        link.onPairing = { [weak self] in self?.stage = .pairing }
        link.onFailure = { [weak self] error in self?.report(error) }
        link.scan()
    }

    func connect(_ device: NearbyPanel) {
        guard let bluetooth, stage == .results || stage == .scanning else { return }
        open(bluetooth, device: device)
    }

    func connectWiFi() {
        disconnect()
        open(PanelAPI())
    }

    private func open(_ api: any PanelTransport, device: NearbyPanel? = nil) {
        let request = revision
        stage = .connecting
        transport = api
        operation = Task {
            do {
                guard revision == request else { return }
                if let device, let link = api as? BluetoothLink { try await link.connect(device.id) }
                guard revision == request else { return }
                let latest = try await api.state()
                guard revision == request else { return }
                panel = latest
                // Keep any image prepared offline when the panel is reached.
                if page != .photo { page = latest.mode }
                devices = []
                stage = .connected
                polling = Task { [weak self] in
                    while !Task.isCancelled {
                        let running = self?.panel?.focus.status == .running || self?.streaming == true
                        do { try await Task.sleep(nanoseconds: running ? 900_000_000 : 2_500_000_000) }
                        catch { return }
                        guard let self, self.revision == request else { return }
                        self.refresh()
                        await self.refreshing?.value
                    }
                }
            } catch {
                if revision == request { report(error) }
            }
        }
    }

    // BLE has one request slot. Preserve order across reads, button actions,
    // and the one in-flight spectrum frame. Never queue a stream of PCM data.
    @discardableResult
    private func enqueue(_ action: @escaping @MainActor () async -> Void) -> Task<Void, Never> {
        let previous = queued
        let next = Task {
            await previous?.value
            if !Task.isCancelled { await action() }
        }
        queued = next
        return next
    }

    private func update(_ latest: Panel) {
        panel = latest
        if streaming && (latest.live != liveID || latest.mode != .music) {
            stopMusic("小屏已切换页面或结束本次律动。")
        }
    }

    private func refresh() {
        guard let api = transport, panel != nil, !writing, refreshing == nil else { return }
        let request = revision
        refreshing = enqueue { [self] in
            defer { if request == revision { refreshing = nil } }
            do {
                let latest = try await api.state()
                if request == revision { update(latest) }
            } catch {
                if request == revision { report(error) }
            }
        }
    }

    private func run(_ action: @escaping @MainActor (any PanelTransport, Int) async throws -> Panel,
                     note: String?) {
        guard let api = transport, ready else { return }
        let request = revision
        writing = true
        operation = enqueue { [self] in
            defer {
                if request == revision {
                    writing = false
                    savingPassword = false
                    progress = nil
                }
            }
            guard request == revision else { return }
            do {
                let latest = try await action(api, request)
                guard request == revision else { return }
                update(latest)
                if let note { inform(note) }
            } catch {
                if request == revision { report(error) }
            }
        }
    }

    func startMusic(file: URL? = nil) {
        guard ready, page == .music, music == nil, panel?.live == "", let api = transport else { return }
        let source = MusicSource(file: file)
        let id = String(format: "%08x", UInt32.random(in: .min ... .max))
        music = source
        source.onFinished = { [weak self, weak source] issue in
            guard let self, let source, self.music === source else { return }
            self.stopMusic(issue?.message ?? "播放完毕")
        }
        musicTask = Task {
            do {
                // Permission prompts and document loading never occupy the BLE slot.
                try Task.checkCancellation()
                try await source.prepare()
                guard music === source else { return }
                let opening = enqueue { [self] in
                    guard music === source else { return }
                    guard panel?.live == "" else { stopMusic("其他设备正在律动。"); return }
                    liveID = id
                    do {
                        let start = Command.live(id, .start)
                        try await api.perform(start)
                        guard music === source else { return }
                        let latest = try await api.state()
                        guard music === source else { return }
                        update(latest)
                        guard start.confirmed(by: latest) else { throw PanelError.rejected }
                        try source.play()
                        streaming = true
                    } catch {
                        if music === source { musicFailed(error) }
                    }
                }
                await opening.value
                while music === source && streaming && !Task.isCancelled {
                    let levels = try await source.nextFrame()
                    if !writing && refreshing == nil && !frameBusy && music === source {
                        sendFrame(levels, source: source, id: id, api: api)
                    }
                    try await Task.sleep(nanoseconds: 50_000_000)
                }
            } catch {
                guard music === source else { return }
                let fallback = file == nil ? MusicIssue.input : MusicIssue.file
                stopMusic(((error as? MusicIssue) ?? fallback).message)
            }
        }
    }

    private func sendFrame(_ levels: [UInt8], source: MusicSource, id: String, api: any PanelTransport) {
        frameBusy = true
        let request = revision
        enqueue { [self] in
            defer { if request == revision { frameBusy = false } }
            guard music === source else { return }
            do {
                try await api.perform(.live(id, .frame(levels)))
            } catch {
                if music === source { musicFailed(error) }
            }
        }
    }

    private func musicFailed(_ error: Error) {
        switch error {
        case let issue as MusicIssue: stopMusic(issue.message)
        case PanelError.rejected: stopMusic("小屏未接受本次律动。请确认其他设备已停止，再重新开始。")
        default: report(error)
        }
    }

    func stopMusic(_ note: String? = nil) {
        guard let source = music else { return }
        musicTask?.cancel()
        musicTask = nil
        source.stop()
        music = nil
        streaming = false
        if let id = liveID, let api = transport {
            liveID = nil
            let request = revision
            // Release the original session only. On link loss the firmware
            // also drops it without requiring another packet from the app.
            enqueue { [weak self] in
                try? await api.perform(.live(id, .stop))
                if self?.revision == request { self?.refresh() }
            }
        }
        if let note { inform(note) }
    }

    func send(_ command: Command, note: String? = nil) {
        run({ api, _ in
            try await api.perform(command)
            try Task.checkCancellation()
            let latest = try await api.state()
            guard command.confirmed(by: latest) else { throw PanelError.rejected }
            return latest
        }, note: note)
    }

    func showHotspot() {
        guard let bluetooth, ready else { return }
        run({ _, _ in try await bluetooth.showHotspot() }, note: nil)
    }

    func changePassword(_ password: String) {
        guard let bluetooth, ready, panel?.apKey == true, HotspotPassword.valid(password) else { return }
        run({ _, request in
            guard let current = self.panel, current.apKey == true else { throw PanelError.rejected }
            self.savingPassword = true
            let result = try await bluetooth.changePassword(password)
            guard request == self.revision else { throw CancellationError() }
            switch result {
            case .saved: self.inform("热点密码已更新。请用新密码重新加入 Wi-Fi。")
            case .unchanged: self.inform("新密码与当前密码相同，热点保持连接。")
            }
            // The device confirms the change directly and never returns its password in state.
            return current
        }, note: nil)
    }

    func upload(_ image: PhotoPacket) {
        guard ready && panel?.storage == true else { return }
        cancelled = false
        progress = 0
        run({ api, request in
            try await api.upload(image) { sent in
                guard self.revision == request, !self.cancelled else { return false }
                self.progress = sent
                return true
            }
        }, note: "图片已保存到小屏")
    }

    func cancelUpload() { cancelled = true }
}
