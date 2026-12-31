import Foundation

// Keep password changes out of Command and its cleartext HTTP routes.
enum HotspotPassword {
    enum Result { case saved, unchanged }

    static func valid(_ password: String) -> Bool {
        (8...63).contains(password.utf8.count) && password.utf8.allSatisfy { (33...126).contains($0) }
    }

    @MainActor
    static func change(_ password: String,
                       using exchange: (String, String) async throws -> String) async throws -> Result {
        guard valid(password) else { throw PanelError.invalid }
        let encoded = password.utf8.map { String(format: "%02x", $0) }.joined()
        switch try await exchange("APKEY " + encoded, "APKEY ") {
        case "APKEY OK": return .saved
        case "APKEY SAME": return .unchanged
        case "APKEY ERROR": throw PanelError.rejected
        default: throw PanelError.incompatible
        }
    }
}

// The operating system protects the BLE connection. No application passcode
// or device address is persisted. Each command is one bounded ASCII message.
enum BLEMessage {
    static let service = "7a2e4a30-6383-47a8-9a8b-090b9c69de22"
    static let control = "7a2e4a34-6383-47a8-9a8b-090b9c69de22"
    static let output = "7a2e4a35-6383-47a8-9a8b-090b9c69de22"
    static let greeting = "MOCHI 4"
    static let photoBytes = 600

    static func line(_ command: Command) throws -> String {
        _ = try command.route
        switch command {
        case .state: return "INFO"
        case let .sync(date, zone):
            return "CLOCK \(Int(date.timeIntervalSince1970)) \(zone.secondsFromGMT(for: date) / 60)"
        case let .mood(value): return "FACE \(value.rawValue)"
        case let .page(value): return "MODE \(value.rawValue)"
        case let .home(value): return "HOME \(value.rawValue)"
        case let .brightness(value): return "BRIGHT \(value)"
        case let .timer(action): return "FOCUS \(action.rawValue.uppercased())"
        case let .durations(times): return "FOCUS SET \(times[0]) \(times[1]) \(times[2])"
        case .photo, .live:
            guard let text = try command.body else { throw PanelError.invalid }
            return text
        }
    }

    static func confirmLiveStart(_ reply: String) throws {
        switch reply {
        case "LIVE OK": return
        case "LIVE ERROR": throw PanelError.rejected
        default: throw PanelError.incompatible
        }
    }

    static func fragments(_ payload: String, limit: Int) throws -> [Data] {
        let bytes = Array(payload.utf8)
        let capacity = min(limit, 244) - 1
        guard capacity >= 1, !bytes.isEmpty, bytes.count <= 832,
              bytes.count <= capacity * 128,
              bytes.allSatisfy({ (32...126).contains($0) }) else { throw PanelError.invalid }
        var chunks: [Data] = []
        for offset in stride(from: 0, to: bytes.count, by: capacity) {
            let next = min(offset + capacity, bytes.count)
            let index = UInt8(chunks.count)
            var packet = Data([next == bytes.count ? index | 0x80 : index])
            packet.append(contentsOf: bytes[offset..<next])
            chunks.append(packet)
        }
        return chunks
    }
}

struct BLEAssembly {
    private var index = 0
    private var buffer = Data()

    mutating func consume(_ packet: Data) throws -> String? {
        guard packet.count >= 2, packet.count <= 244, let tag = packet.first else {
            throw PanelError.incompatible
        }
        if tag & 127 == 0 { index = 0; buffer.removeAll(keepingCapacity: true) }
        guard Int(tag & 127) == index, packet.count - 1 + buffer.count <= 832,
              packet.dropFirst().allSatisfy({ (32...126).contains($0) }) else {
            throw PanelError.incompatible
        }
        buffer.append(contentsOf: packet.dropFirst())
        index += 1
        guard tag & 128 != 0 else { return nil }
        let line = String(decoding: buffer, as: UTF8.self)
        index = 0
        buffer.removeAll(keepingCapacity: true)
        return line
    }
}

@MainActor
protocol PanelTransport: AnyObject {
    func state() async throws -> Panel
    func perform(_ command: Command) async throws
    func upload(_ image: PhotoPacket, progress: (Int) -> Bool) async throws -> Panel
}
