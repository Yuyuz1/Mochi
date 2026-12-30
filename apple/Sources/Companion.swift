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
    @Published var page: Page = .face

    private var transport: (any PanelTransport)?
    private var bluetooth: BluetoothLink?
    private var revision = 0
    private var polling: Task<Void, Never>?
    private var refreshing: Task<Void, Never>?
    private var operation: Task<Void, Never>?
    private var noticeTask: Task<Void, Never>?

    var ready: Bool { panel != nil && !writing }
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
        revision += 1
        polling?.cancel()
        refreshing?.cancel()
        operation?.cancel()
        noticeTask?.cancel()
        polling = nil
        refreshing = nil
        operation = nil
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
                        let running = self?.panel?.focus.status == .running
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

    // One read may be in flight when a button is tapped. Let it finish before
    // the command so its response cannot be mistaken for an acknowledgement.
    private func refresh() {
        guard let api = transport, ready, refreshing == nil else { return }
        let request = revision
        refreshing = Task {
            defer { if request == revision { refreshing = nil } }
            do {
                let latest = try await api.state()
                if request == revision { panel = latest }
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
        operation = Task {
            defer {
                if request == revision {
                    writing = false
                    savingPassword = false
                    progress = nil
                }
            }
            await refreshing?.value
            guard request == revision else { return }
            do {
                let latest = try await action(api, request)
                guard request == revision else { return }
                panel = latest
                if let note { inform(note) }
            } catch {
                if request == revision { report(error) }
            }
        }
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
