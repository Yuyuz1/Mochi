import Foundation

@main
@MainActor
struct ProtocolTests {
    static func main() async throws {
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let zone = TimeZone(secondsFromGMT: -12_600)!
        let clock = Command.sync(now, zone)
        let clockLine = try BLEMessage.line(clock)
        let route = try clock.route
        precondition(clockLine == "CLOCK 1800000000 -210")
        precondition(route == "time?epoch=1800000000&offset=-210")
        precondition(Home.allCases.map(\.rawValue).sorted() == ["clock", "face", "photo"])
        precondition((try? Command.durations([91, 5, 15]).route) == nil)
        precondition((try? BLEMessage.line(.durations([1, 31, 1]))) == nil)
        precondition((try? BLEMessage.line(.brightness(101))) == nil)
        precondition((try? BLEMessage.fragments("INFO\n", limit: 20)) == nil)
        precondition((try? BLEMessage.fragments(String(repeating: "A", count: 833), limit: 20)) == nil)
        precondition((try? Panel.decode(Data("{}".utf8))) == nil)

        let commands: [(Command, String)] = [
            (.state, "INFO"), (.page(.focus), "MODE focus"), (.home(.photo), "HOME photo"),
            (.mood(.sleepy), "FACE 5"), (.brightness(0), "BRIGHT 0"),
            (.timer(.start), "FOCUS START"), (.durations([25, 5, 15]), "FOCUS SET 25 5 15"),
            (.photo("PHOTO CLEAR"), "PHOTO CLEAR")
        ]
        for (command, expected) in commands {
            let line = try BLEMessage.line(command)
            precondition(line == expected)
        }

        let red: [UInt8] = [255, 0, 0, 255]
        let image = try PhotoPacket(rgba: Array(Array(repeating: red, count: 240 * 240).joined()))
        precondition(image.id == "e9f2a5ff" && image.data.count == 115_200)
        precondition(Array(image.data.prefix(2)) == [0, 248])
        precondition(image.block(39).hasPrefix("PHOTO DATA 112320 "))
        let payload = image.data.prefix(BLEMessage.photoBytes).base64EncodedString()
        let line = "PHOTO DATA 114600 \(payload)"
        for limit in [20, 64, 182, 244, 512] {
            let chunks = try BLEMessage.fragments(line, limit: limit)
            var receiver = BLEAssembly()
            var result: String?
            for (i, packet) in chunks.enumerated() {
                precondition(packet.count <= min(limit, 244))
                precondition(Int(packet.first! & 127) == i)
                precondition(result == nil)
                result = try receiver.consume(packet)
            }
            precondition(result == line)
            do {
                _ = try receiver.consume(chunks[1])
                preconditionFailure("Accepted out-of-order BLE fragment")
            } catch PanelError.incompatible { }
        }
        print("BLE framing, commands, RGB565 and CRC32 passed")
        if let arg = CommandLine.arguments.dropFirst().first, let port = UInt16(arg) {
            try await testHTTP(port, clock: clock, image: image)
        }
    }

    static func testHTTP(_ port: UInt16, clock: Command, image: PhotoPacket) async throws {
        let api = PanelAPI(testPort: port)
        let initial = try await api.state()
        precondition(initial.storage && !initial.photo && !initial.time)
        let commands: [Command] = [
            clock, .page(.clock), .mood(.shy), .home(.face), .brightness(33),
            .page(.focus), .durations([45, 10, 20]), .timer(.start), .timer(.pause),
            .timer(.skip), .timer(.reset), .page(.music), .page(.photo)
        ]
        for command in commands {
            try await api.perform(command)
            let state = try await api.state()
            precondition(command.confirmed(by: state))
        }
        do {
            _ = try await api.upload(image) { $0 < PhotoPacket.blockSize * 2 }
            preconditionFailure("Upload cancellation ignored")
        } catch is CancellationError { }
        let afterCancel = try await api.state()
        precondition(!afterCancel.photo)
        var progress: [Int] = []
        let uploaded = try await api.upload(image) { progress.append($0); return true }
        precondition(uploaded.photo && uploaded.photoId == image.id)
        precondition(progress == Array(stride(from: 0, through: image.data.count, by: PhotoPacket.blockSize)))
        try await api.perform(.photo("PHOTO CLEAR"))
        let final = try await api.state()
        precondition(!final.photo && final.photoId.isEmpty)
        print("Local HTTP commands, photo cancellation, upload and clear passed")
    }
}
