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
        try await testHotspot()
        try testSpectrum()
        try testLive()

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

    static func testHotspot() async throws {
        let state = """
        {"version":4,"mode":"clock","home":"clock","face":0,"brightness":50,
         "online":false,"usb":false,"ble":false,"time":false,"weather":false,
         "temp10":0,"code":0,"playing":false,"audio":false,"storage":true,"photo":false,
         "photoId":"","focus":{"phase":"work","status":"idle","left":1500,"rounds":0,"times":[25,5,15]}}
        """
        let legacy = try Panel.decode(Data(state.utf8))
        precondition(legacy.apKey == nil && legacy.live == nil)
        for id in ["00000000", "ff0a1234", "", "abcdABCD", "0000000", "1a2345678", "livehere"] {
            let json = state.replacingOccurrences(of: "\"version\":4", with: "\"version\":4,\"live\":\"\(id)\"")
            let decoded = try? Panel.decode(Data(json.utf8))
            if id.isEmpty || LiveAudio.validID(id) {
                precondition(decoded?.live == id)
            } else {
                precondition(decoded == nil)
            }
        }
        let updated = state.replacingOccurrences(of: "\"version\":4", with: "\"version\":4,\"apKey\":true,\"pair\":false")
        let current = try Panel.decode(Data(updated.utf8))
        precondition(current.apKey == true && current.pair == false)

        let sample = "Az09!~\\\""
        let max = String(repeating: "~", count: 63)
        for invalid in ["", "1234567", max + "!", " 12345678", "12345678 ", "1234567\n", "1234567\u{7f}", "12345678中"] {
            do {
                _ = try await HotspotPassword.change(invalid) { _, _ in
                    preconditionFailure("Invalid password reached the transport")
                }
                preconditionFailure("Invalid password accepted")
            } catch PanelError.invalid { }
        }
        let saved = try await HotspotPassword.change(sample) { line, expected in
            precondition(line == "APKEY 417a3039217e5c22" && expected == "APKEY ")
            return "APKEY OK"
        }
        precondition(saved == .saved)
        let unchanged = try await HotspotPassword.change(max) { line, _ in
            precondition(line == "APKEY " + String(repeating: "7e", count: 63))
            var receiver = BLEAssembly()
            var assembled: String?
            for packet in try BLEMessage.fragments(line, limit: 20) {
                assembled = try receiver.consume(packet)
            }
            precondition(assembled == line)
            return "APKEY SAME"
        }
        precondition(unchanged == .unchanged)
        for reply in ["APKEY ERROR", "APKEY OK extra", "STATE {}", ""] {
            var writes = 0
            do {
                _ = try await HotspotPassword.change(sample) { _, _ in
                    writes += 1
                    if reply.isEmpty { throw CancellationError() }
                    return reply
                }
                preconditionFailure("Unconfirmed change reported success")
            } catch PanelError.rejected { precondition(reply == "APKEY ERROR") }
            catch PanelError.incompatible { precondition(reply == "APKEY OK extra" || reply == "STATE {}") }
            catch is CancellationError { precondition(reply.isEmpty) }
            precondition(writes == 1)
        }
        print("Hotspot capability, validation, BLE encoding and acknowledgements passed")
    }

    static func testSpectrum() throws {
        for rate in [8_000.0, 44_100.0, 48_000.0, 96_000.0, 192_000.0] {
            var fft = Spectrum(sampleRate: rate)
            let zero = [Float](repeating: 0, count: fft.size)
            precondition(fft.measure([zero]) == Spectrum.silence)
            precondition(fft.measure([[.nan]]) == Spectrum.silence)
            let invalid = [Float](repeating: .nan, count: fft.size)
            precondition(fft.measure([invalid]) == Spectrum.silence)
            var last = -1
            for hz in [95.0, 440.0, 2_000.0, 10_000.0] where hz < rate * 0.45 {
                let step = 2 * Double.pi * hz / rate
                let signal = (0..<fft.size).map { Float(sin(step * Double($0)) * 0.4) }
                let levels = fft.measure([signal, signal.map { -$0 }])
                guard levels.count == 16, let peak = levels.max(), let position = levels.firstIndex(of: peak)
                else { preconditionFailure("Missing spectrum") }
                precondition(peak > 100 && position > last, "Unexpected \(hz) Hz peak at \(rate) Hz")
                last = position
                precondition(fft.measure([zero]) == Spectrum.silence)
            }
        }
        print("16-band spectrum, stereo phase, non-finite input and silence passed")
    }

    static func testLive() throws {
        let id = "0123abcd"
        let data = (0..<16).map { UInt8($0 * 17) }
        let commands: [(LiveAudio, String)] = [
            (.start, "START"), (.frame(data), "00112233445566778899aabbccddeeff"), (.stop, "STOP")
        ]
        for (action, suffix) in commands {
            let command = Command.live(id, action)
            let route = try command.route
            let body = try command.body
            let line = try BLEMessage.line(command)
            precondition(route == "live" && body == line && line == "LIVE \(id) \(suffix)")
            var receiver = BLEAssembly()
            var result: String?
            for packet in try BLEMessage.fragments(line, limit: 20) { result = try receiver.consume(packet) }
            precondition(result == line)
        }
        for bad in ["", "0123ABCd", "0123456z", "1234567", "123456789", "1234567 "] {
            precondition((try? BLEMessage.line(.live(bad, .start))) == nil)
        }
        for count in [0, 15, 17] {
            let invalid = Command.live(id, .frame([UInt8](repeating: 1, count: count)))
            precondition((try? BLEMessage.line(invalid)) == nil)
        }
        try BLEMessage.confirmLiveStart("LIVE OK")
        do {
            try BLEMessage.confirmLiveStart("LIVE ERROR")
            preconditionFailure("An occupied panel accepted the session")
        } catch PanelError.rejected { }
        do {
            try BLEMessage.confirmLiveStart("LIVE OK extra")
            preconditionFailure("Malformed live acknowledgement accepted")
        } catch PanelError.incompatible { }
        print("Mobile audio commands, BLE frames and start acknowledgement passed")
    }

    static func testLiveHTTP(_ api: PanelAPI) async throws {
        let id = "0000abcd"
        let start = Command.live(id, .start)
        let frame = Command.live(id, .frame([UInt8](repeating: 78, count: 16)))
        let stop = Command.live(id, .stop)
        try await api.perform(start)
        let owner = try await api.state()
        precondition(start.confirmed(by: owner))
        do {
            try await api.perform(.live("eeeeffff", .start))
            preconditionFailure("Another mobile device took the stream")
        } catch PanelError.rejected { }
        try await api.perform(.live(id, .frame(Spectrum.silence)))
        let quiet = try await api.state()
        precondition(quiet.audio && !quiet.playing)
        try await api.perform(frame)
        let playing = try await api.state()
        precondition(playing.audio && playing.playing && frame.confirmed(by: playing))
        try await api.perform(stop)
        let released = try await api.state()
        precondition(released.live == "" && stop.confirmed(by: released))
        do {
            try await api.perform(frame)
            preconditionFailure("Stale frame accepted after stop")
        } catch PanelError.rejected { }
        try await api.perform(start)
        try await api.perform(.page(.face))
        let changed = try await api.state()
        precondition(changed.live == "" && changed.mode == .face)
        print("Live HTTP start, ownership, bands, stop and page change passed")
    }

    static func testHTTP(_ port: UInt16, clock: Command, image: PhotoPacket) async throws {
        let api = PanelAPI(testPort: port)
        let initial = try await api.state()
        precondition(initial.storage && !initial.photo && !initial.time && initial.apKey == true)
        precondition(initial.live == "")
        try await testLiveHTTP(api)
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
