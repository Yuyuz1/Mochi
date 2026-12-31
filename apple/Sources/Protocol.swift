import Foundation

enum Page: String, Codable, CaseIterable {
    case clock, face, photo, focus, music

    var title: String {
        switch self {
        case .clock: return "时钟天气"
        case .face: return "Mochi"
        case .photo: return "自定义图片"
        case .focus: return "番茄钟"
        case .music: return "音乐律动"
        }
    }

    var symbol: String {
        switch self {
        case .clock: return "clock"
        case .face: return "face.smiling"
        case .photo: return "photo"
        case .focus: return "timer"
        case .music: return "waveform"
        }
    }
}

// The firmware accepts exactly these three values at startup.
enum Home: String, Codable, CaseIterable {
    case clock, face, photo

    var title: String {
        switch self {
        case .clock: return "时钟"
        case .face: return "Mochi"
        case .photo: return "图片"
        }
    }
}

enum Mood: Int, Codable, CaseIterable {
    case gentle, happy, curious, shy, surprised, sleepy
    var title: String { ["乖巧", "开心", "好奇", "害羞", "惊讶", "困困"][rawValue] }
}

struct Focus: Decodable {
    enum Phase: String, Decodable {
        case work, short, long

        var index: Int {
            switch self {
            case .work: return 0
            case .short: return 1
            case .long: return 2
            }
        }

        var title: String { ["专注", "短休息", "长休息"][index] }
    }

    enum Status: String, Decodable {
        case idle, running, paused, done
    }

    let phase: Phase
    let status: Status
    let left: Int
    let rounds: Int
    let times: [Int]

    static let initial = Focus(phase: .work, status: .idle, left: 1500, rounds: 0, times: [25, 5, 15])
    var canEdit: Bool { status == .idle || status == .done }
    var duration: Int { times[phase.index] * 60 }

    static func valid(_ times: [Int]) -> Bool {
        times.count == 3 && (1...90).contains(times[0]) &&
            (1...30).contains(times[1]) && (1...60).contains(times[2])
    }
}

struct Panel: Decodable {
    let version: Int
    let mode: Page
    let home: Home
    let face: Mood
    let brightness: Int
    let online, usb, ble: Bool
    let apKey, pair: Bool?
    let time, weather: Bool
    let temp10, code: Int
    let playing, audio: Bool
    // Missing on older firmware, empty when no mobile source holds the screen.
    let live: String?
    let storage, photo: Bool
    let photoId: String
    let focus: Focus

    static func decode(_ data: Data) throws -> Panel {
        guard data.count <= 4096, let state = try? JSONDecoder().decode(Panel.self, from: data),
              state.version == 4, (0...100).contains(state.brightness),
              (0...65535).contains(state.focus.rounds), Focus.valid(state.focus.times),
              (0...state.focus.duration).contains(state.focus.left),
              state.photoId.utf8.count == (state.photo ? 8 : 0),
              state.photoId.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
              state.live.map({ $0.isEmpty || LiveAudio.validID($0) }) ?? true,
              (-1000...800).contains(state.temp10), (0...99).contains(state.code)
        else { throw PanelError.incompatible }
        return state
    }
}

enum PanelError: Error {
    case incompatible, invalid, rejected, unconfirmed
}

enum TimerCommand: String {
    case start, pause, skip, reset
}

enum LiveAudio {
    case start, stop, frame([UInt8])

    static func validID(_ id: String) -> Bool {
        id.utf8.count == 8 && id.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    func line(_ id: String) throws -> String {
        guard Self.validID(id) else { throw PanelError.invalid }
        let prefix = "LIVE \(id) "
        switch self {
        case .start: return prefix + "START"
        case .stop: return prefix + "STOP"
        case let .frame(bands):
            guard bands.count == 16 else { throw PanelError.invalid }
            return prefix + bands.map { String(format: "%02x", $0) }.joined()
        }
    }
}

enum Command {
    case state, sync(Date, TimeZone)
    case page(Page), mood(Mood), home(Home), brightness(Int)
    case timer(TimerCommand), durations([Int])
    case photo(String)
    case live(String, LiveAudio)

    func confirmed(by state: Panel) -> Bool {
        switch self {
        case .state: return true
        case .sync: return state.time
        case let .page(page): return state.mode == page
        case let .mood(mood): return state.face == mood && state.mode == .face
        case let .home(home): return state.home == home
        case let .brightness(value): return state.brightness == value
        case let .durations(times): return state.focus.times == times
        case let .photo(line): return line == "PHOTO CLEAR" && !state.photo
        case let .live(id, .stop): return state.live != id
        case let .live(id, _): return state.live == id && state.mode == .music
        case .timer(.start): return state.focus.status == .running
        case .timer(.pause): return state.focus.status == .paused || state.focus.status == .done
        case .timer(.reset): return state.focus.status == .idle && state.focus.rounds == 0
        case .timer(.skip): return state.focus.status == .idle || state.focus.status == .done
        }
    }

    var route: String {
        get throws {
            switch self {
            case .state: return "state"
            case let .sync(date, zone):
                let epoch = Int(date.timeIntervalSince1970)
                let offset = zone.secondsFromGMT(for: date) / 60
                guard (1609459200...2147483646).contains(epoch), (-720...840).contains(offset) else {
                    throw PanelError.invalid
                }
                return "time?epoch=\(epoch)&offset=\(offset)"
            case let .page(page): return "set?mode=\(page.rawValue)"
            case let .mood(mood): return "set?face=\(mood.rawValue)"
            case let .home(home): return "set?home=\(home.rawValue)"
            case let .brightness(number):
                guard (0...100).contains(number) else { throw PanelError.invalid }
                return "set?brightness=\(number)"
            case let .timer(action): return "focus?action=\(action.rawValue)"
            case let .durations(times):
                guard Focus.valid(times) else { throw PanelError.invalid }
                return "focus?action=set&work=\(times[0])&short=\(times[1])&long=\(times[2])"
            case .photo: return "photo"
            case .live: return "live"
            }
        }
    }

    var body: String? {
        get throws {
            switch self {
            case let .photo(text): return text
            case let .live(id, action): return try action.line(id)
            default: return nil
            }
        }
    }
}

// The firmware expects little-endian RGB565 + CRC32, split into six-row blocks.
struct PhotoPacket {
    static let width = 240
    static let byteCount = width * width * 2
    static let blockSize = width * 6 * 2
    static let blocks = width / 6
    let data: Data
    let id: String

    init(rgba: [UInt8]) throws {
        guard rgba.count == Self.width * Self.width * 4 else { throw PanelError.invalid }
        var bytes = Data(capacity: Self.width * Self.width * 2)
        for i in stride(from: 0, to: rgba.count, by: 4) {
            let r = rgba[i], g = rgba[i+1], b = rgba[i+2]
            bytes.append(((g & 28) << 3) | (b >> 3))
            bytes.append((r & 248) | (g >> 5))
        }
        var checksum = UInt32.max
        for byte in bytes {
            checksum ^= UInt32(byte)
            for _ in 0..<8 {
                checksum = (checksum >> 1) ^ ((checksum & 1) == 1 ? 0xedb88320 : 0)
            }
        }
        id = String(format: "%08x", ~checksum)
        data = bytes
    }

    func block(_ index: Int) -> String {
        let offset = index * Self.blockSize
        let payload = data.subdata(in: offset..<(offset + Self.blockSize)).base64EncodedString()
        return "PHOTO DATA \(offset) \(payload)"
    }
}
