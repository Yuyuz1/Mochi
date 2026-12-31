import AVFoundation
import SwiftUI
#if os(iOS)
import UIKit
#endif

enum MusicIssue: Error {
    case denied, input, file, interrupted

    var message: String {
        switch self {
        case .denied: return "请在系统「隐私与安全性」中允许使用麦克风，或改用本地音频。"
        case .input: return "麦克风暂不可用。请检查输入设备后重试。"
        case .file: return "无法播放此文件。请选择已下载、不含 DRM 的单声道或立体声音频。"
        case .interrupted: return "音频已中断，请检查输入或输出设备后重新开始。"
        }
    }
}

// Keep access to the user-selected document only for playback. Opening a file
// can block on a file provider, so prepare it off the main thread.
private final class AudioDocument: @unchecked Sendable {
    let audio: AVAudioFile
    private let scope: URL?

    init(_ url: URL) throws {
        guard url.isFileURL else { throw MusicIssue.file }
        let acquired = url.startAccessingSecurityScopedResource()
        do {
            let file = try AVAudioFile(forReading: url, commonFormat: .pcmFormatFloat32, interleaved: false)
            guard file.length > 0, (1...2).contains(file.processingFormat.channelCount),
                  (8_000.0...192_000.0).contains(file.processingFormat.sampleRate) else { throw MusicIssue.file }
            audio = file
            scope = acquired ? url : nil
        } catch {
            if acquired { url.stopAccessingSecurityScopedResource() }
            throw MusicIssue.file
        }
    }

    deinit { scope?.stopAccessingSecurityScopedResource() }
}

// The tap only copies into a bounded circular buffer. It never waits for
// analysis, UI, or the radio, and never enqueues buffers or writes audio.
private final class AudioWindow: @unchecked Sendable {
    private let lock = NSLock()
    private let size: Int
    private var channels: [[Float]]
    private var head = 0
    private var fresh = false

    init(size: Int, channels: Int) {
        self.size = size
        self.channels = (0..<channels).map { _ in [Float](repeating: 0, count: size) }
    }

    func receive(_ buffer: AVAudioPCMBuffer, _: AVAudioTime) {
        guard let data = buffer.floatChannelData, buffer.frameLength > 0, lock.try() else { return }
        defer { lock.unlock() }
        guard Int(buffer.format.channelCount) >= channels.count else { return }
        let count = Int(buffer.frameLength)
        let kept = min(size, count)
        for channel in channels.indices {
            let source = data[channel]
            for i in 0..<kept {
                channels[channel][(head + i) % size] = source[(count - kept + i) * buffer.stride]
            }
        }
        head = (head + kept) % size
        fresh = true
    }

    func read() -> [[Float]]? {
        lock.lock()
        defer { lock.unlock() }
        guard fresh else { return nil }
        fresh = false
        return channels.map { Array($0[head...]) + Array($0[..<head]) }
    }
}

private actor Analyzer {
    private var spectrum: Spectrum
    private var previous = Spectrum.silence
    private var lastInput = ProcessInfo.processInfo.systemUptime

    init(_ spectrum: Spectrum) { self.spectrum = spectrum }

    func read(_ window: AudioWindow) throws -> [UInt8] {
        let now = ProcessInfo.processInfo.systemUptime
        if let channels = window.read() {
            previous = spectrum.measure(channels)
            lastInput = now
        }
        guard now - lastInput < 1.5 else { throw MusicIssue.interrupted }
        return now - lastInput < 0.25 ? previous : Spectrum.silence
    }
}

@MainActor
final class MusicSource: ObservableObject {
    @Published private(set) var levels = Spectrum.silence
    let file: URL?
    var onFinished: ((MusicIssue?) -> Void)?
    private let engine = AVAudioEngine()
    private var observers: [NSObjectProtocol] = []
    private var tapped: AVAudioNode?
    private var player: AVAudioPlayerNode?
    private var document: AudioDocument?
    private var window: AudioWindow?
    private var analyzer: Analyzer?
    #if os(iOS)
    private var activeSession = false
    private var savedIdleTimer: Bool?
    #endif

    init(file: URL?) { self.file = file }

    func prepare() async throws {
        if let file {
            let opened = try await Task.detached(priority: .userInitiated) { try AudioDocument(file) }.value
            try Task.checkCancellation()
            document = opened
        } else {
            let granted = await AVCaptureDevice.requestAccess(for: .audio)
            try Task.checkCancellation()
            guard granted else { throw MusicIssue.denied }
        }
        #if os(iOS)
        let session = AVAudioSession.sharedInstance()
        if document == nil {
            // Keep other apps playing. Avoid forcing the speaker on a headset.
            try session.setCategory(.playAndRecord, mode: .default, options: [.mixWithOthers, .allowBluetoothA2DP])
        } else {
            try session.setCategory(.playback, mode: .default)
        }
        try session.setActive(true)
        activeSession = true
        if document == nil && session.currentRoute.outputs.contains(where: { $0.portType == .builtInReceiver }) {
            try session.overrideOutputAudioPort(.speaker)
        }
        #endif

        let node: AVAudioNode
        if let document {
            let output = engine.outputNode.outputFormat(forBus: 0)
            guard output.channelCount > 0, output.sampleRate > 0 else { throw MusicIssue.interrupted }
            let player = AVAudioPlayerNode()
            engine.attach(player)
            engine.connect(player, to: engine.mainMixerNode, format: document.audio.processingFormat)
            self.player = player
            node = engine.mainMixerNode
        } else {
            let input = engine.inputNode
            let hardware = input.inputFormat(forBus: 0)
            guard hardware.channelCount > 0, hardware.sampleRate > 0 else { throw MusicIssue.input }
            node = input
        }
        let format = node.outputFormat(forBus: 0)
        guard format.channelCount > 0, (8_000.0...192_000.0).contains(format.sampleRate),
              format.commonFormat == .pcmFormatFloat32 else { throw MusicIssue.interrupted }
        let spectrum = Spectrum(sampleRate: format.sampleRate)
        let window = AudioWindow(size: spectrum.size, channels: min(2, Int(format.channelCount)))
        self.window = window
        analyzer = Analyzer(spectrum)
        node.installTap(onBus: 0, bufferSize: 1024, format: nil, block: window.receive)
        tapped = node
        engine.prepare()
        try engine.start()
        observeAudioChanges()
    }

    private func observeAudioChanges() {
        let center = NotificationCenter.default
        // Never tear down an engine inside its own configuration callback.
        observers.append(center.addObserver(forName: .AVAudioEngineConfigurationChange,
                                             object: engine, queue: nil) { [weak self] _ in
            Task { @MainActor in self?.onFinished?(.interrupted) }
        })
        #if os(iOS)
        let session = AVAudioSession.sharedInstance()
        observers.append(center.addObserver(forName: AVAudioSession.interruptionNotification,
                                             object: session, queue: nil) { [weak self] note in
            guard let type = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
                  type == AVAudioSession.InterruptionType.began.rawValue else { return }
            Task { @MainActor in self?.onFinished?(.interrupted) }
        })
        observers.append(center.addObserver(forName: AVAudioSession.routeChangeNotification,
                                             object: session, queue: nil) { [weak self] note in
            guard let value = note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt,
                  let reason = AVAudioSession.RouteChangeReason(rawValue: value),
                  reason == .oldDeviceUnavailable || reason == .noSuitableRouteForCategory else { return }
            Task { @MainActor in self?.onFinished?(.interrupted) }
        })
        #endif
    }

    // Local playback only begins after the screen accepts this session.
    func play() throws {
        guard engine.isRunning else { throw MusicIssue.interrupted }
        #if os(iOS)
        // The foreground visualization stops on lock. Keep it visible only
        // after the panel accepts the stream, never during a permission prompt.
        savedIdleTimer = UIApplication.shared.isIdleTimerDisabled
        UIApplication.shared.isIdleTimerDisabled = true
        #endif
        if let player, let document {
            player.scheduleFile(document.audio, at: nil, completionCallbackType: .dataPlayedBack) { [weak self] _ in
                Task { @MainActor in self?.onFinished?(nil) }
            }
            player.play()
        }
    }

    func nextFrame() async throws -> [UInt8] {
        guard engine.isRunning, let analyzer, let window else { throw MusicIssue.interrupted }
        let data = try await analyzer.read(window)
        try Task.checkCancellation()
        if levels != data { levels = data }
        return data
    }

    func stop() {
        onFinished = nil
        for observer in observers { NotificationCenter.default.removeObserver(observer) }
        observers.removeAll()
        player?.stop()
        engine.stop()
        tapped?.removeTap(onBus: 0)
        tapped = nil
        player = nil
        document = nil
        window = nil
        analyzer = nil
        #if os(iOS)
        if let savedIdleTimer {
            UIApplication.shared.isIdleTimerDisabled = savedIdleTimer
            self.savedIdleTimer = nil
        }
        if activeSession {
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
            activeSession = false
        }
        #endif
    }
}
